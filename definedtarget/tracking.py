"""XX against its listed twin: does the fund's daily mark follow the listed S&P 500 call? Pure functions only.

Plain words
- XX holds one SPY call (strike 995.01, expiry 2030-01-10). Its near twin is the listed S&P 500 call with strike 10,000
  and expiry 2029-12-21. To compare the two, each listed quote is turned into an implied vol in SPY terms, moved to
  XX's strike, and set beside the implied vol of XX's own mark. The difference is the GAP, in vol points.
- Accrued dividend: SPY's price holds the dividend that SPY has collected and not yet paid; the S&P 500 does not. So
      a_t = next projected dividend x (days since the last ex-date / days between the two ex-dates), 0 on an ex-date
      rho_t = S&P 500 / (SPY - a_t)
  is the S&P/SPY ratio that belongs with a forward net of dividends. The plain ratio reads the listed vol too high or
  too low by about 0.1 points just before an ex-date (tests/test_tracking.py, check 2).
- Translated vol L: the listed mid vol at the strike 995.01 x rho, on the straight line in log-strike through the
  9,500 and 10,000 calls (the same line is extended when that strike is a little above 10,000); without a 9,500 quote,
  the 10,000 vol. The translated twin is XX's own option priced at L. Gap g = (vol of XX's mark) - L.
- Events: a large day is a close-to-close S&P 500 move of at least 1.0% in size. Every average over large days is
  signed by the index move, never by the gap itself (noise in one close would then look like a reversal):
      D0 = mean of sign(r_t) y_t,   D1 = mean of sign(r_t) y_(t+1),   D01 = mean of sign(r_t) (y_t + y_(t+1)).
- Intervals: 90% Student t on the large-day values. Fewer than 5 values: the mean and the count, no interval.
- Nothing here looks ahead: every value at a close uses that close and earlier ones only (dividends are cut at the
  close; the Dec-2028/Dec-2029 slope of case "term" is the latest one seen so far).
- Added after the first look at the results (the study's docstring says why): a cap on the width of the listed quote, the
  Dec-2028 10,000 call as a second benchmark (gap28 = vol of XX's mark - its mid vol, at the strike 10,000), prices at
  their own clock time, intervals on runs of large days, and the power and coverage of the study's own rules.
Used by scripts/xx_vs_listed_study.py; judged in tests/test_tracking.py. Exploratory: this module holds no pass band
and imports no verdict code.
"""
import json
import math
from dataclasses import dataclass, field, replace
from datetime import date

import numpy as np
from numba import njit
from scipy import stats as sps

from . import calendar as nyse
from . import dividends as dv
from . import pricing, valuation
from .forward import listed, strips

XX_STRIKE, XX_EXPIRY = 995.01, date(2030, 1, 10)
LISTED_EXPIRY, SHORT_EXPIRY = date(2029, 12, 21), date(2028, 12, 15)
OPTIONS = 0.48                                   # one-share options per XX share (FINDINGS F1)
SLIDE = 0.01                                     # FINDINGS F12: 1.0 vol point per 10% fall
MIN_EVENTS = 5
CHAIN, STRIPS = "chain", "strips"
SHORT = "short"                                  # a reading that holds the Dec-2028 10,000 call only
MARK_MINUTES = 15.0                              # after the close: the clock time that the vendor's marks fit


# ---------------------------------------------------------------- inputs

@dataclass(frozen=True)
class Close:
    """One fund close. history: SPY dividends [(ex_date, amount)]; only those known at the close are ever used."""
    day: date
    spy: float
    spx: float
    curve: object
    history: tuple
    nav: float
    market: float
    mark: float
    clean: bool = True
    late: tuple = ()                             # ((minutes after the close, SPY), ...), rising; used by clock cases only

    def known(self):
        return [(d, a) for d, a in self.history if d <= self.day]


@dataclass(frozen=True)
class Reading:
    """One saved listed reading: quotes {strike: (bid, ask)} for Dec-2029 and the Dec-2028 10,000 call, if read."""
    source: str
    market_time: object
    quotes: dict
    short: tuple = None


@dataclass(frozen=True)
class Case:
    """The conventions of one run; the defaults are the base case, each sensitivity changes one field."""
    plain_ratio: bool = False                    # S&P / SPY without the accrued dividend
    spread: float = 0.0                          # added to both curves
    late: bool = False                           # prefer the strips reading (about 16:13) where both exist
    continuous: bool = False                     # continuous dividend yield for both options (with the plain ratio)
    quadratic: bool = False                      # quadratic smile through the mids from 9,000 to 11,000
    next_session: bool = False                   # value XX's mark at the next session
    term: bool = False                           # add the Dec-2028 to Dec-2029 slope for the extra 20 days
    drop: tuple = ()                             # closes to treat as missing
    clean_only: bool = False
    threshold: float = 1.0                       # percent move of the S&P 500 that makes a large day
    max_half: float = math.inf                   # drop listed closes with a wider half-spread (vol points)
    mark_clock: bool = False                     # XX's mark is solved with SPY 15 minutes after the close
    quote_clock: bool = False                    # the listed vol is solved with the index at the quote's market time


BASE = Case()


def read_reply(text, read_utc, source):
    """(close date, Reading) from one saved TradingView reply, or a ValueError that says why it does not count.

    The 10,000 call must have a two-sided quote (bid > 0, ask >= bid) and a known feed delay, and its market time (read
    time minus the delay) must lie in [16:00, 16:15) New York on a session. Other expiries are never read as Dec-2029."""
    if source not in (CHAIN, STRIPS):
        raise ValueError(f"unknown source {source!r}")
    quotes, _missing = (listed if source == CHAIN else strips).parse(text)
    key = listed.option_symbol(10000)
    if key not in quotes:
        raise ValueError("no usable two-sided quote for the 10,000 call")
    delay = strips.row_delay(_mode(text, key))
    if delay is None:
        raise ValueError("no known feed delay for the 10,000 call")
    close, market, ok = listed.p3_market_time(read_utc, delay)
    if not ok:
        raise ValueError(f"market time {market.strftime('%H:%M:%S')} lies outside 16:00 to 16:15 New York")
    q = {k: quotes[listed.option_symbol(k)] for k in sorted(set(listed.STRIKES) | set(strips.STRIKES))
         if listed.option_symbol(k) in quotes}
    return close, Reading(source, market, q, quotes.get(strips.option_symbol("281215", 10000)))


def read_short(text, read_utc):
    """(close date, Reading of the Dec-2028 10,000 call alone) from one strips reply: the rules of read_reply, applied to
    this call, so a close without a Dec-2029 quote can still have it. ValueError if it does not count."""
    quotes, _missing = strips.parse(text)
    key = strips.option_symbol("281215", 10000)
    delay = strips.row_delay(_mode(text, key)) if key in quotes else None
    if delay is None:
        raise ValueError("no usable two-sided quote with a known delay for the Dec-2028 10,000 call")
    close, market, ok = listed.p3_market_time(read_utc, delay)
    if not ok:
        raise ValueError(f"market time {market.strftime('%H:%M:%S')} lies outside 16:00 to 16:15 New York")
    return close, Reading(SHORT, market, {}, quotes[key])


def _mode(text, symbol):
    return json.loads(text)["data"][symbol].get("update_mode")


# ---------------------------------------------------------------- one close

def accrued_dividend(history, day, growth=dv.DEFAULT_GROWTH):
    """The part of SPY's next dividend that SPY's price already holds (0 on an ex-date)."""
    known = [(d, a) for d, a in history if d <= day]
    last = dv.check_fresh(known, day)
    nxt = dv.project(known, day, date(day.year + 1, day.month, 1), growth)[0]
    return nxt.amount * (day - last).days / (nxt.ex_date - last).days


def spy_after(close, minutes):
    """SPY this many minutes after the close (straight line between the saved prices); NaN outside them."""
    if len(close.late) < 2 or not close.late[0][0] <= minutes <= close.late[-1][0]:
        return float("nan")
    return float(np.interp(minutes, *zip(*close.late)))


def moved(close, spy):
    """The close with SPY at another level and the S&P 500 moved with it (the same ratio to SPY less its accrual)."""
    a = accrued_dividend(close.known(), close.day)
    return replace(close, spy=spy, spx=close.spx * (spy - a) / (close.spy - a))


def quote_minutes(reading):
    """Minutes from 16:00 New York to a reading's market time."""
    t = reading.market_time
    return (t.hour - 16) * 60 + t.minute + t.second / 60.0


def ratio(close, case=BASE):
    """S&P 500 per unit of SPY: on SPY net of its accrued dividend, or plain (case.plain_ratio, case.continuous)."""
    a = 0.0 if case.plain_ratio or case.continuous else accrued_dividend(close.known(), close.day)
    return close.spx / (close.spy - a)


def inputs(close, expiry, case=BASE, strike=XX_STRIKE):
    return valuation.Inputs(close.day, close.spy, strike, expiry, close.curve.shifted(case.spread), close.known(),
                            mode="continuous" if case.continuous else "discrete")


def terms(close, expiry, case=BASE):
    """(forward, discount factor, years) of SPY for `expiry` at the close. case.next_session values XX (and only XX) at
    the next session, with SPY less any dividend that goes ex by then."""
    inp = inputs(close, expiry, case)
    if case.next_session and expiry == XX_EXPIRY:
        nxt = nyse.next_session(close.day)
        gone = 0.0 if case.continuous else sum(d.amount for d in dv.project(close.known(), close.day, nxt))
        return valuation.forward(inp, as_of=nxt, spot=close.spy - gone)[:3]
    return valuation.forward(inp)[:3]


def solve(price, F, K, DF, tau):
    """Implied vol, NaN unless it lies strictly inside the solver's limits."""
    s = pricing.implied_vol(price, F, K, DF, tau)
    return s if pricing.VOL_LO * 10 < s < pricing.VOL_HI * 0.99 else float("nan")


def quote_vols(close, strike, quote, case=BASE, expiry=LISTED_EXPIRY):
    """(bid, mid, ask) vols of a listed S&P 500 call in SPY terms; NaN where one does not solve."""
    rho = ratio(close, case)
    F, DF, tau = terms(close, expiry, case)
    bid, ask = quote
    return tuple(solve(p / rho, F, strike / rho, DF, tau) for p in (bid, 0.5 * (bid + ask), ask))


def pick(close, readings, case=BASE):
    """The reading that counts for a close: the earliest whose 10,000 bid, mid and ask all solve, from the chain first
    and then the strips (case.late: the strips first). None if there is none."""
    for source in ((STRIPS, CHAIN) if case.late else (CHAIN, STRIPS)):
        for r in sorted((r for r in readings if r.source == source), key=lambda r: r.market_time):
            if 10000 in r.quotes and all(map(math.isfinite, quote_vols(close, 10000, r.quotes[10000], case))):
                return r
    return None


def translated_vols(close, reading, case=BASE):
    """(bid, mid, ask) vols of the listed calls at XX's strike (see the module docstring)."""
    rho = ratio(close, case)
    v = {k: quote_vols(close, k, reading.quotes[k], case) for k in (9500, 10000) if k in reading.quotes}
    if 9500 not in v or not all(map(math.isfinite, v[9500])):
        line = v[10000]
    else:
        w = (math.log(XX_STRIKE * rho) - math.log(9500.0)) / (math.log(10000.0) - math.log(9500.0))
        line = tuple(a + w * (b - a) for a, b in zip(v[9500], v[10000]))
    if case.quadratic:
        pts = [(math.log(k / (XX_STRIKE * rho)), quote_vols(close, k, q, case)[1])
               for k, q in reading.quotes.items() if 9000 <= k <= 11000]
        pts = [(x, y) for x, y in pts if math.isfinite(y)]
        if len(pts) < 6:
            return (float("nan"),) * 3
        mid = float(np.polyfit(*zip(*pts), 2)[2])
        return line[0] - line[1] + mid, mid, line[2] - line[1] + mid
    return line


def term_slope(close, reading, case=BASE):
    """Vol per year of maturity between the Dec-2028 and Dec-2029 10,000 calls of one strips reading (NaN if absent)."""
    if reading is None or reading.short is None:
        return float("nan")
    a = quote_vols(close, 10000, reading.short, case, SHORT_EXPIRY)[1]
    b = quote_vols(close, 10000, reading.quotes[10000], case)[1]
    return (b - a) / ((LISTED_EXPIRY - SHORT_EXPIRY).days / 365.0)


def short_vol(close, readings, case=BASE):
    """(mid vol, half-spread) in points of the Dec-2028 10,000 call: the earliest reading whose bid, mid and ask solve."""
    for r in sorted((r for r in readings if r.source == SHORT), key=lambda r: r.market_time):
        at = moved(close, spy_after(close, quote_minutes(r))) if case.quote_clock else close
        if math.isfinite(at.spy):
            lo, mid, hi = quote_vols(at, 10000, r.short, case, SHORT_EXPIRY)
            if all(map(math.isfinite, (lo, mid, hi))):
                return 100.0 * mid, 50.0 * (hi - lo)
    return float("nan"), float("nan")


# ---------------------------------------------------------------- all closes

@dataclass
class Frame:
    """Arrays with one entry per close (consecutive sessions); vols in points, r in percent, NaN where missing."""
    days: list
    col: dict = field(default_factory=dict)
    case: Case = BASE

    def __getattr__(self, name):
        try:
            return self.__dict__["col"][name]
        except KeyError:
            raise AttributeError(name) from None

    def at(self, day):
        return self.days.index(day)


COLUMNS = ("spy", "spx", "nav", "market", "mark", "F", "DF", "tau", "X", "L", "L_bid", "L_ask", "h", "g", "twin",
           "rho", "bid", "ask", "v10k", "delta", "gamma", "theta", "rho_1pct", "zero", "ex_div", "r", "S", "S_h")


def build(closes, readings, case=BASE):
    """Frame for a list of Close on consecutive sessions and {day: [Reading]}. Vols in points (X, L, h, g, v10k)."""
    days = [c.day for c in closes]
    if days != nyse.sessions(days[0], days[-1]):
        raise ValueError("the closes must be consecutive sessions, each once")
    n = len(closes)
    c = {k: np.full(n, np.nan) for k in COLUMNS}
    c["clean"] = np.array([x.clean for x in closes])
    slope = float("nan")
    for i, x in enumerate(closes):
        for k in ("spy", "spx", "nav", "market", "mark"):
            c[k][i] = getattr(x, k)
        if i:
            c["r"][i] = 100.0 * (x.spx / closes[i - 1].spx - 1.0)
            c["ex_div"][i] = sum(d.amount for d in dv.project(closes[i - 1].known(), days[i - 1], x.day))
        own = x
        if case.mark_clock:
            own = moved(x, spy_after(x, MARK_MINUTES))
            if not math.isfinite(own.spy):                       # no price at that time: nothing about XX is known
                for k in ("nav", "market", "mark"):
                    c[k][i] = np.nan
                continue
            c["spy"][i] = own.spy
        F, DF, tau = terms(own, XX_EXPIRY, case)
        X = solve(x.mark, F, XX_STRIKE, DF, tau)
        c["F"][i], c["DF"][i], c["tau"][i], c["X"][i] = F, DF, tau, 100.0 * X
        c["zero"][i] = -math.log(DF) / tau
        v = valuation.value(inputs(own, XX_EXPIRY, case), X)
        c["delta"][i], c["gamma"][i], c["theta"][i], c["rho_1pct"][i] = (v["delta"], v["gamma"], v["theta_1d"],
                                                                          v["rho_1pct"])
        c["rho"][i] = ratio(x, case)
        if x.day in case.drop:
            for k in ("X", "market", "nav", "mark"):
                c[k][i] = np.nan
            continue
        got = readings.get(x.day, ())
        c["S"][i], c["S_h"][i] = short_vol(x, got, case)
        s = [term_slope(x, r, case) for r in got if r.source == STRIPS and 10000 in r.quotes]
        slope = next((z for z in s if math.isfinite(z)), slope)
        r = pick(x, got, case)
        if r is None:
            continue
        at = moved(x, spy_after(x, quote_minutes(r))) if case.quote_clock else x
        if not math.isfinite(at.spy):
            continue
        lo, mid, hi = translated_vols(at, r, case)
        if 50.0 * (hi - lo) > case.max_half:
            continue
        if case.term:
            shift = slope * (XX_EXPIRY - LISTED_EXPIRY).days / 365.0
            lo, mid, hi = lo + shift, mid + shift, hi + shift
        c["L_bid"][i], c["L"][i], c["L_ask"][i] = 100.0 * lo, 100.0 * mid, 100.0 * hi
        c["bid"][i], c["ask"][i] = r.quotes[10000]
        c["v10k"][i] = 100.0 * quote_vols(x, 10000, r.quotes[10000], case)[1]
        if math.isfinite(mid):
            c["twin"][i] = pricing.call_price(F, XX_STRIKE, DF, tau, mid)
    c["h"] = (c["L_ask"] - c["L_bid"]) / 2.0
    c["g"] = c["X"] - c["L"]
    c["g28"] = c["X"] - c["S"]
    return Frame(days, c, case)


def reprice(f, i, vol_points):
    """XX's option at close i with another vol (points)."""
    return pricing.call_price(f.F[i], XX_STRIKE, f.DF[i], f.tau[i], vol_points / 100.0)


def nav_effect(f, i0, i1):
    """The change of the gap from close i0 to i1 as a share of NAV at i0 (percent): the mark at i1 less XX's option
    repriced with the vol that XX's mark had at i0 plus the change of the listed vol."""
    vol = f.X[i0] + f.L[i1] - f.L[i0]
    if not math.isfinite(vol):
        return float("nan")
    return 100.0 * OPTIONS * (f.mark[i1] - reprice(f, i1, vol)) / f.nav[i0]


def daily(f, what):
    """One-session changes, aligned with the close where they end (NaN first, and where a close is missing):
    'gap' or 'gap28' (points), 'nav_effect' (% of NAV) or 'premium' (points of NAV). case.clean_only blanks unclean
    days."""
    n = len(f.days)
    if what == "nav_effect":
        y = np.array([np.nan] + [nav_effect(f, i - 1, i) for i in range(1, n)])
    else:
        level = {"gap": f.g, "gap28": f.g28, "premium": premium(f)}[what]
        y = np.concatenate([[np.nan], np.diff(level)])
    return np.where(f.clean, y, np.nan) if f.case.clean_only else y


def premium(f):
    """Market price over NAV, less 1, in percent."""
    return 100.0 * (f.market / f.nav - 1.0)


def nav_at_close(base, clock):
    """NAV with the option moved back from SPY 15 minutes after the close (frame `clock`) to SPY at the close (frame
    `base`), at the vol that the mark has at its own clock time. NaN where that time has no price."""
    back = np.array([reprice(base, i, clock.X[i]) if math.isfinite(clock.X[i]) else np.nan for i in range(len(base.days))])
    return base.nav - OPTIONS * (base.mark - back)


# ---------------------------------------------------------------- statistics

@dataclass(frozen=True)
class Interval:
    """A mean with its 90% t interval (NaN below MIN_EVENTS), leave-one-out range and the count of each sign."""
    n: int
    mean: float
    half: float
    loo_lo: float
    loo_hi: float
    up: int
    down: int

    @property
    def lo(self):
        return self.mean - self.half

    @property
    def hi(self):
        return self.mean + self.half


def interval(x, conf=0.90):
    x = np.asarray(x, dtype=float)
    n = x.size
    if n == 0:
        return Interval(0, *(float("nan"),) * 4, 0, 0)
    m = float(x.mean())
    half = float("nan")
    if n >= MIN_EVENTS:
        half = float(sps.t.ppf(0.5 + conf / 2, n - 1) * x.std(ddof=1) / math.sqrt(n))
    loo = (x.sum() - x) / (n - 1) if n > 1 else np.array([float("nan")])
    return Interval(n, m, half, float(loo.min()), float(loo.max()), int((x > 0).sum()), int((x < 0).sum()))


def signed_changes(r, y, threshold=1.0, side=0):
    """(D0, D1, D01 values, large day?), one entry per close, for the large days of r (percent): side 0 = both, -1 =
    falls, +1 = rises. y[t] is the change that ends at t, NaN where missing; D1 pairs day t with the next session's."""
    r, y = np.asarray(r, dtype=float), np.asarray(y, dtype=float)
    s = np.where(np.abs(r) >= threshold, np.sign(r), 0.0)           # NaN compares False: no event
    if side:
        s = np.where(s == side, s, 0.0)
    nxt = np.concatenate([y[1:], [np.nan]])
    d0, d1 = s * y, s * nxt
    return d0, d1, d0 + d1, s != 0


def event_values(r, y, threshold=1.0, side=0):
    """The usable D0, D1 and D01 values of signed_changes, as three arrays."""
    d0, d1, d01, big = signed_changes(r, y, threshold, side)
    return tuple(d[big & np.isfinite(d)] for d in (d0, d1, d01))


@njit(cache=True)
def _event_moments(R, Y, threshold):
    """(runs x 3 x 3) count, mean and standard deviation of the D0, D1 and D01 values of each row; both signs."""
    out = np.zeros((R.shape[0], 3, 3))
    for i in range(R.shape[0]):
        n, s1, s2 = np.zeros(3), np.zeros(3), np.zeros(3)
        for t in range(R.shape[1]):
            if not abs(R[i, t]) >= threshold:
                continue
            sg = 1.0 if R[i, t] > 0 else -1.0
            a = sg * Y[i, t]
            b = sg * Y[i, t + 1] if t + 1 < R.shape[1] else np.nan
            for j, v in enumerate((a, b, a + b)):
                if v == v:
                    n[j] += 1
                    s1[j] += v
                    s2[j] += v * v
        for j in range(3):
            out[i, j, 0] = n[j]
            if n[j] > 1:
                m = s1[j] / n[j]
                out[i, j, 1] = m
                out[i, j, 2] = math.sqrt(max(s2[j] - n[j] * m * m, 0.0) / (n[j] - 1))
    return out


def event_intervals_many(R, Y, threshold=1.0, conf=0.90):
    """(counts, means, half-widths), each runs x 3 (D0, D1, D01), for many simulated samples at once. Half-widths are
    NaN below MIN_EVENTS. The same statistics as interval(event_values(...))."""
    o = _event_moments(np.asarray(R, dtype=float), np.asarray(Y, dtype=float), threshold)
    n = o[:, :, 0]
    ok = n >= MIN_EVENTS
    t = np.full(n.shape, np.nan)
    t[ok] = sps.t.ppf(0.5 + conf / 2, n[ok] - 1)
    return n, o[:, :, 1], t * o[:, :, 2] / np.sqrt(np.where(n > 0, n, np.nan))


def run_interval(r, y, threshold=1.0, conf=0.90):
    """[(mean, half-width, runs)] for D0, D1 and D01 with one cluster per run of consecutive large days, t(runs - 1)."""
    d0, d1, d01, big = signed_changes(r, y, threshold)
    out = []
    for v in (d0, d1, d01):
        at = np.flatnonzero(big & np.isfinite(v))
        runs = np.cumsum(np.concatenate([[0], np.diff(at) > 1])) if at.size else at
        k = len(set(runs.tolist()))
        if k < MIN_EVENTS:
            out.append((float(v[at].mean()) if at.size else float("nan"), float("nan"), k))
            continue
        sums = np.bincount(runs, weights=v[at] - v[at].mean())
        se = math.sqrt(k / (k - 1) * float(sums @ sums)) / at.size
        out.append((float(v[at].mean()), float(sps.t.ppf(0.5 + conf / 2, k - 1) * se), k))
    return out


NO_WORD = "no difference this sample can show"


def tracking_word(d0, d1, d01):
    """The word for D0, D1 and D01 of the gap change. Objects with .lo and .hi; NaN limits decide nothing."""
    if d0.lo > 0:
        return "overshoots" if d1.hi < 0 else "steeper"
    if d0.hi < 0:
        flat, slow = d01.hi < 0, d1.lo > 0
        if flat and slow:
            return "flatter and slower"
        if slow:
            return "slower"
        if flat:
            return "flatter"
    return NO_WORD


WORD_SIGNS = {"steeper": (1, 0, 0), "overshoots": (1, -1, 0), "flatter": (-1, 0, -1), "slower": (-1, 1, 0),
              "flatter and slower": (-1, 1, -1)}


def signs_hold(word, means):
    """Do the point estimates (D0, D1, D01) keep the signs that a word rests on? True for NO_WORD (it rests on none)."""
    return all(s == 0 or s * m > 0 for s, m in zip(WORD_SIGNS.get(word, (0, 0, 0)), means))


def reverses(d0, d1, d01):
    """A premium change that comes back the next day: D0 and D1 exclude 0 with opposite signs, D01 includes 0."""
    away = (d0.lo > 0 and d1.hi < 0) or (d0.hi < 0 and d1.lo > 0)
    return bool(away and d01.lo <= 0 <= d01.hi)


def inside_quote(f):
    """Share of closes where the gap is within the median half-spread of its own median."""
    g, h = f.g[np.isfinite(f.g)], np.nanmedian(f.h)
    return float(np.mean(np.abs(g - np.median(g)) <= h))


def rms(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(np.sqrt(np.mean(x * x))) if x.size else float("nan")


def wander(g, lag=10):
    """RMS gap change over `lag` sessions divided by the RMS over one: 1.0 for independent noise, sqrt(lag) for a
    random walk."""
    g = np.asarray(g, dtype=float)
    return rms(g[lag:] - g[:-lag]) / rms(np.diff(g))


def wander_power(have, walk, one_day, runs=20_000, seed=0):
    """Share of made-up samples in which the wander rule (above 1.8) finds a true gap that walks `walk` points a day,
    behind independent quote noise that makes the RMS one-session change `one_day` points. have: the usable closes."""
    noise = math.sqrt(max(one_day ** 2 - walk ** 2, 0.0) / 2.0)
    g = np.random.default_rng(seed)
    G = np.cumsum(walk * g.standard_normal((runs, len(have))), axis=1) + noise * g.standard_normal((runs, len(have)))
    G[:, ~np.asarray(have)] = np.nan
    far, near = G[:, 10:] - G[:, :-10], np.diff(G, axis=1)
    return float(np.mean(np.sqrt(np.nanmean(far * far, 1) / np.nanmean(near * near, 1)) > 1.8))


def coverage(r, half, share=0.25, walk=0.05, runs=20_000, seed=0, threshold=1.0):
    """((coverage of D0, D1, D01), false-word rate) of the 90% intervals for a vendor with no bias, on given index moves
    r and quote half-spreads (NaN = no quote): noise per close = share x its half-spread, plus a walk of the gap."""
    g = np.random.default_rng(seed)
    n = len(r)
    G = g.standard_normal((runs, n)) * share * np.asarray(half) + np.cumsum(walk * g.standard_normal((runs, n)), axis=1)
    Y = np.concatenate([np.full((runs, 1), np.nan), np.diff(G, axis=1)], axis=1)
    _, m, h = event_intervals_many(np.broadcast_to(np.asarray(r, dtype=float), (runs, n)), Y, threshold)
    lo, hi = m - h, m + h
    word = (lo[:, 0] > 0) | ((hi[:, 0] < 0) & ((lo[:, 1] > 0) | (hi[:, 2] < 0)))
    return tuple(float(x) for x in np.mean(np.abs(m) <= h, axis=0)), float(word.mean())


# ---------------------------------------------------------------- the model ladder

RUNGS = {1: "elasticity x SPY move", 2: "+ gamma", 3: "+ time, rates, ex-date dividend", 4: "full repricing, old vol",
         5: "full repricing + the F12 slide", 6: "full repricing + the listed vol change",
         7: "full repricing at XX's own new vol (identity)", 8: "full repricing + the Dec-2028 vol change"}


def predict(f, i0, i1):
    """{rung: predicted NAV return in percent} from close i0 to i1. Greeks, vol and cash come from i0. Cash per share is
    NAV less 0.48 marks, held flat. Rungs 6 and 8 are NaN without their listed vols at both closes."""
    nav, dS = f.nav[i0], f.spy[i1] - f.spy[i0]
    p1 = f.delta[i0] * dS
    p2 = p1 + 0.5 * f.gamma[i0] * dS * dS
    p3 = (p2 + f.theta[i0] * (f.days[i1] - f.days[i0]).days + f.rho_1pct[i0] * 100.0 * (f.zero[i1] - f.zero[i0])
          + f.delta[i0] * float(np.sum(f.ex_div[i0 + 1:i1 + 1])))
    old = f.mark[i0]
    slide = 100.0 * SLIDE * math.log(f.spx[i1] / f.spx[i0]) / math.log(0.9)
    vols = {4: f.X[i0], 5: f.X[i0] + slide, 6: f.X[i0] + f.L[i1] - f.L[i0], 7: f.X[i1],
            8: f.X[i0] + f.S[i1] - f.S[i0]}
    out = {1: p1, 2: p2, 3: p3}
    out.update({k: (reprice(f, i1, v) - old if math.isfinite(v) else float("nan")) for k, v in vols.items()})
    return {k: 100.0 * OPTIONS * v / nav for k, v in out.items()}


def ladder_errors(f):
    """{rung: actual minus predicted NAV return, % of NAV, one entry per close (NaN first)}."""
    n = len(f.days)
    out = {k: np.full(n, np.nan) for k in RUNGS}
    for i in range(1, n):
        actual = 100.0 * (f.nav[i] / f.nav[i - 1] - 1.0)
        for k, v in predict(f, i - 1, i).items():
            out[k][i] = actual - v
    return out


def helps(err_with, err_without):
    """(does the first ladder rung have the lower RMSE?, and in every leave-one-out sample?)"""
    a, b = np.asarray(err_with) ** 2, np.asarray(err_without) ** 2
    if a.size < 2:
        return False, False
    return bool(a.sum() < b.sum()), bool(np.all(a.sum() - a < b.sum() - b))


# ---------------------------------------------------------------- what each holder got

def multiples(f, i0, i1, spread0, spread1, dividends=()):
    """End value of $1 for each holder. spread0/1: the fund's bid/ask spread as a share of price at each end; half of it
    is paid each way. dividends: [(ex_date, amount)] of SPY, reinvested at the close of the ex-date."""
    mid = 0.5 * (f.bid + f.ask)
    spy = f.spy[i1] / f.spy[i0]
    for d, a in dividends:
        if f.days[i0] < d <= f.days[i1]:
            spy *= 1.0 + a / f.spy[f.at(d)]
    return {"XX at NAV": f.nav[i1] / f.nav[i0], "XX at the market price": f.market[i1] / f.market[i0],
            "XX after half the spread each way": f.market[i1] * (1 - spread1 / 2) / (f.market[i0] * (1 + spread0 / 2)),
            "listed call at mid": mid[i1] / mid[i0], "listed call, buy at ask, sell at bid": f.bid[i1] / f.ask[i0],
            "translated twin": f.twin[i1] / f.twin[i0], "SPY with dividends": spy}


def bridge(f, i0, i1, spread0, spread1):
    """The log return from the listed mid to XX after spreads, in steps that add up exactly."""
    m = multiples(f, i0, i1, spread0, spread1)
    chain = [("listed call at mid", m["listed call at mid"]), ("strike and expiry", m["translated twin"]),
             ("the mark against the listed mid", f.mark[i1] / f.mark[i0]), ("cash and fee", m["XX at NAV"]),
             ("market price against NAV", m["XX at the market price"]),
             ("half the spread each way", m["XX after half the spread each way"])]
    logs = [math.log(v) for _, v in chain]
    out = [(chain[0][0], logs[0])] + [(chain[k][0], logs[k] - logs[k - 1]) for k in range(1, len(chain))]
    return out, logs[-1]


def span_differences(f, lag):
    """XX's NAV return minus the listed call's mid return, in points, over every pair of usable closes `lag` apart."""
    mid = 0.5 * (f.bid + f.ask)
    d = 100.0 * (f.nav[lag:] / f.nav[:-lag] - mid[lag:] / mid[:-lag])
    return d[np.isfinite(d)]


def end_dates(f, start, least=5):
    """XX's NAV return minus the listed call's mid return (points) from one start to every usable close at least `least`
    sessions later."""
    i, mid = f.at(start), 0.5 * (f.bid + f.ask)
    d = 100.0 * (f.nav / f.nav[i] - mid / mid[i])[i + least:]
    return d[np.isfinite(d)]


def shares_per_contract(rho):
    """XX shares with the same option exposure as one listed contract (100 index calls)."""
    return 100.0 * rho / OPTIONS


def implied_spot(price, strike, expiry, close):
    """The SPY level inside a deep in-the-money SPY call: price + strike x DF + PV of the dividends before expiry."""
    tau = (expiry - close.day).days / 365.0
    divs = dv.project(close.known(), close.day, expiry)
    return price + strike * close.curve.df(tau) + dv.pv_dividends(divs, close.day, close.curve)


def vendor_level_error(closes, deep, spots=None):
    """Daily change of the SPY level inside the vendor's deep in-the-money SPY calls, minus SPY's own change (percent
    of SPY; NaN first and where no call spans both closes). deep: {day: {(strike, expiry): price}}. The median runs over
    the calls held at both closes, so a call that enters or leaves moves nothing. spots: SPY per close at another clock
    time (default: the closes)."""
    out = np.full(len(closes), np.nan)
    spots = [c.spy for c in closes] if spots is None else spots
    for i in range(1, len(closes)):
        a, b = closes[i - 1], closes[i]
        both = sorted(set(deep.get(a.day, {})) & set(deep.get(b.day, {})))
        if both:
            moves = [implied_spot(deep[b.day][k], *k, b) - implied_spot(deep[a.day][k], *k, a) for k in both]
            out[i] = 100.0 * (float(np.median(moves)) - (spots[i] - spots[i - 1])) / a.spy
    return out
