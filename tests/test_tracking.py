"""definedtarget.tracking and scripts/xx_vs_listed_study.py: XX against its listed twin. Synthetic data only.

The made-up world: the real sessions 2026-10-14 to 2026-12-21, an index path of fat-tailed moves, SPY = index / 10.045
plus its accrued dividend, listed quotes from a smile that is a straight line in log-strike, and a fund whose vendor
marks its option by a rule that the test plants. Judges (fixed 2026-12-25, before the study's first run on real data):
1. A planted constant gap of 0.40 points comes back to 1e-9 across weekends, the clock change and the ex-date.
2. Break case: with accrued dividends in SPY, the plain S&P/SPY ratio shows a sawtooth in the listed vol (more than 0.05
   points into the ex-date, and a snap back); the accrued-dividend ratio shows none (1e-9).
3. The translated twin equals the direct price of XX's option on the same smile (1e-9).
4. Planted vendors get the right word: yesterday's listed vol (slower), half the vol move (flatter), 1.6 times the move
   (steeper), the listed vol itself with quote noise (no word). The listed vol of this world rises with the index, so
   "half" and "1.6 times" act in the direction of the price.
5. A vendor with no bias and noisy quotes gets a word in at most 12% of 2,000 samples.
6. The 90% intervals of D0, D1 and D01 cover the truth in 87% to 96% of samples on the real calendar gaps.
7. A stale market price gives "reverses"; a constant premium does not.
8. NAV made by full repricing: rung 4 is exact, rung 1 misses by the convexity, rung 7 is an identity, the ex-date adds
   nothing to rungs 3 and 4.
9. The bridge adds up to the total (1e-12).
10. The filters refuse a 16:16:52 quote, a zero ask, a crossed quote and a wrong expiry; the chain wins over the strips.
11. Changes to data after a close leave every value at that close unchanged.
12. A second route (plain loops, a bisection vol solver, its own Black-76) agrees to 1e-8.
13. Firewall: the source imports no verdict code; the output holds neither "pass" nor "fail".
14. Mutations of the source (flipped sign, same-day elasticity, dropped dividend, ask used for a sale, one-day shifts and
    others) are caught by a short battery of planted checks.
Added after the look (2026-12-25, with the study's section of that name):
15. Marks struck 15 minutes after the close, and quotes at their own time, give back the planted vols only in the clock
    cases; NAV moved back to the close equals a direct repricing.
16. The Dec-2028 benchmark, the width cap, intervals on runs, the end-date differences: planted answers or plain loops.
17. A second calibration on a harder pattern: large days in runs of up to 5, noise that follows uneven quote widths.
    Coverage 85% to 96%; a false word in at most 12% of samples.
18. The protocol of the first run is still in the script (its SHA-256 is pinned); the inputs are cut at a fixed time;
    the output holds no equal-exposure dollars and no vol change of one side alone.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import re
import statistics
import types
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import numpy as np
from scipy import stats as sps

from _harness import ROOT, check, raises

from definedtarget import calendar as nyse, curves, dividends as dv, tracking as tr
from definedtarget.forward import listed, strips

DAYS = nyse.sessions(date(2026, 10, 14), date(2026, 12, 21))
EX = date(2026, 12, 18)
HISTORY = ((date(2025, 12, 19), 1.99), (date(2026, 3, 20), 1.80), (date(2026, 6, 18), 1.90), (date(2026, 9, 18), 1.89),
           (EX, 2.30))
RHO0 = 10.045
GONE = {date(2026, 10, 28), date(2026, 11, 3), date(2026, 11, 16), date(2026, 11, 27), date(2026, 12, 7)}
STRIKES = listed.STRIKES


# ---------------------------------------------------------------- the second route: nothing here calls tracking.py

def ncdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black(F, K, DF, tau, vol):
    s = vol * math.sqrt(tau)
    d1 = math.log(F / K) / s + 0.5 * s
    return DF * (F * ncdf(d1) - K * ncdf(d1 - s))


def bisect_vol(price, F, K, DF, tau):
    lo, hi = 1e-4, 3.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if black(F, K, DF, tau, mid) < price else (lo, mid)
    return 0.5 * (lo + hi)


def plain_dividends(day, until):
    """[(ex, pay, amount)] after `day` up to `until`, from the last four known payments, grown at 5% a year."""
    known = [x for x in HISTORY if x[0] <= day][-4:]
    base, last = sum(a for _, a in known) / 4, known[-1][0]
    out = []
    for y in range(day.year, until.year + 1):
        for m in (3, 6, 9, 12):
            first = date(y, m, 1)
            ex = first + timedelta(days=(4 - first.weekday()) % 7 + 14)
            while not nyse.is_session(ex):
                ex -= timedelta(days=1)
            if max(day, last) < ex <= until:
                pay = date(ex.year + (ex.month >= 11), (ex.month + 1) % 12 + 1, 1) - timedelta(days=1)
                while not nyse.is_session(pay):
                    pay -= timedelta(days=1)
                out.append((ex, pay, base * 1.05 ** ((ex - last).days / 365)))
    return out


def plain_df(curve, t):
    """The discount factor by a hand-written straight line through the curve's zero rates."""
    x, y = list(curve.grid), list(curve.zero_rates)
    if t <= x[0]:
        return math.exp(-y[0] * t)
    j = next(i for i in range(1, len(x)) if x[i] >= t)
    return math.exp(-t * (y[j - 1] + (y[j] - y[j - 1]) * (t - x[j - 1]) / (x[j] - x[j - 1])))


def plain_terms(day, spy, curve, expiry):
    tau = (expiry - day).days / 365
    pv = sum(a * plain_df(curve, (pay - day).days / 365) for _, pay, a in plain_dividends(day, expiry))
    DF = plain_df(curve, tau)
    return (spy - pv) / DF, DF, tau


def plain_accrued(day):
    last = [x for x, _ in HISTORY if x <= day][-1]
    ex, _, amount = plain_dividends(day, date(2027, 12, 31))[0]
    return amount * (day - last).days / (ex - last).days


# ---------------------------------------------------------------- the made-up world

def smile(atm, K, rho=RHO0):
    return atm - 0.165 * math.log(K / 10000.0)


def world(seed=1, sd=1.3, vendor=None, vol_beta=0.0, vol_noise=0.0, half=0.004, quote_noise=0.0, stale=0.0,
          prem=0.01, moves=None, curve_moves=True, clock=False):
    """(closes, readings, listed at-the-10,000-strike vols). vendor(i, L) gives the vol of the mark at close i, L being
    the true listed vols at XX's strike. half: half the quoted spread as a share of the mid. SPY less its accrual drifts
    on a straight line for an hour after each close; clock=True strikes the marks and the quotes at their own time on it."""
    g = np.random.default_rng(seed)
    drift = 0.0002 * np.random.default_rng(seed + 1000).standard_normal(len(DAYS))         # share of SPY per minute
    n = len(DAYS)
    r = sd * g.standard_t(4, n) / math.sqrt(2.0) if moves is None else np.asarray(moves, dtype=float)
    spx = 7500.0 * np.cumprod(1.0 + r / 100.0)
    big = np.where(np.abs(r) >= 1.0, np.sign(r), 0.0)
    big[0] = 0.0
    atm = 0.17 + np.cumsum(vol_beta * big + vol_noise * g.standard_normal(n)) / 100.0
    L = [smile(a, tr.XX_STRIKE * RHO0) for a in atm]
    closes, readings = [], {}
    navs = []
    for i, d in enumerate(DAYS):
        up = 0.0002 * math.sin(i) if curve_moves else 0.0
        curve = curves.Curve(d, {0.25: 0.041 + up, 1.0: 0.043 + up, 3.0: 0.046 + up, 5.0: 0.047 + up, 30.0: 0.05 + up})
        spy = spx[i] / RHO0 + plain_accrued(d)
        acc = plain_accrued(d)
        then = lambda mins, i=i, spy=spy, acc=acc: acc + (spy - acc) * (1 + drift[i] * mins)  # noqa: E731
        F, DF, tau = plain_terms(d, then(15) if clock else spy, curve, tr.XX_EXPIRY)
        mark = black(F, tr.XX_STRIKE, DF, tau, vendor(i, L) if vendor else L[i])
        navs.append(0.48 * mark + 0.22)
        closes.append(tr.Close(d, spy, spx[i], curve, HISTORY, navs[-1],
                               (1 + prem) * ((1 - stale) * navs[-1] + stale * navs[max(i - 1, 0)]), mark,
                               late=((0, spy), (20, then(20)), (60, then(60)))))
        if d >= date(2026, 10, 19) and d not in GONE:
            F, DF, tau = plain_terms(d, then(5) if clock else spy, curve, tr.LISTED_EXPIRY)
            e = quote_noise * g.standard_normal() / 100.0
            q = {}
            for K in STRIKES:
                m = RHO0 * black(F, K / RHO0, DF, tau, smile(atm[i], K) + e)
                q[K] = (m * (1 - half), m * (1 + half))
            F, DF, tau = plain_terms(d, then(13) if clock else spy, curve, tr.SHORT_EXPIRY)
            m = RHO0 * black(F, 10000 / RHO0, DF, tau, smile(atm[i], 10000) - 0.005)
            t = datetime(d.year, d.month, d.day, 16, 5)
            readings[d] = [tr.Reading(tr.CHAIN, t, q),
                           tr.Reading(tr.STRIPS, t + timedelta(minutes=8), {k: q[k] for k in (9000, 9500, 10000)}, (m, m)),
                           tr.Reading(tr.SHORT, t + timedelta(minutes=8), {}, (m * (1 - half), m * (1 + half)))]
    return closes, readings, np.array(L)


# 1. A planted constant gap.
closes, readings, L = world(vendor=lambda i, v: v[i] + 0.0040, vol_noise=0.1)
f = tr.build(closes, readings)
have = np.isfinite(f.g)
check("a planted gap of 0.40 points comes back to 1e-9 (weekends, clock change, ex-date)",
      have.sum() == 40 and np.max(np.abs(f.g[have] - 0.40)) < 1e-7 and np.max(np.abs(f.X - 100 * L - 0.40)) < 1e-7,
      (have.sum(), np.nanmax(np.abs(f.g - 0.40))))
check("... to 1e-9 as a decimal vol, with no jump at the ex-date",
      np.nanmax(np.abs(f.g - 0.40)) / 100 < 1e-9 and abs(f.g[f.at(EX)] - f.g[f.at(EX) - 1]) < 1e-7)

# 2. The sawtooth of the plain ratio.
plain = tr.build(closes, readings, replace(tr.BASE, plain_ratio=True))
i = f.at(EX)
err_plain, err_base = plain.L - 100 * L, f.L - 100 * L
check(f"break case: the plain ratio misreads the listed vol just before the ex-date ({err_plain[i - 1]:+.3f} points) and "
      f"snaps back ({err_plain[i]:+.3f})", abs(err_plain[i - 1]) > 0.05 and abs(err_plain[i]) < 0.01, err_plain[-6:])
check("the accrued-dividend ratio shows no sawtooth (1e-9)", np.nanmax(np.abs(err_base)) / 100 < 1e-9)
check("the accrued dividend is 0 on an ex-date and grows with the days",
      tr.accrued_dividend(HISTORY, EX) == 0.0 and tr.accrued_dividend(HISTORY[:4], date(2026, 12, 17))
      > tr.accrued_dividend(HISTORY[:4], date(2026, 11, 2)) > 0.0)

# 3. The translated twin.
exact = [black(*plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)[:1], tr.XX_STRIKE,
               *plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)[1:], L[k]) for k, c in enumerate(closes)]
check("the translated twin equals the direct price of XX's option on the same smile (1e-9)",
      np.nanmax(np.abs(f.twin - exact)) < 1e-9 * 100 and np.isfinite(f.twin).sum() == 40, np.nanmax(np.abs(f.twin - exact)))
quad = tr.build(closes, readings, replace(tr.BASE, quadratic=True))
check("a quadratic smile through a straight line gives the same vols (1e-9)", np.nanmax(np.abs(quad.L - f.L)) < 1e-7)
short = tr.build(closes, readings, replace(tr.BASE, term=True))
check("the term slope adds slope x 20 days", np.nanmax(np.abs(short.L - f.L - 0.5 * 20 / 371)) < 2e-3
      and np.nanmin(np.abs(short.L - f.L)) > 0.02, np.nanmax(np.abs(short.L - f.L - 0.5 * 20 / 371)))
nxt = tr.build(closes, readings, replace(tr.BASE, next_session=True))
j = f.at(EX) - 1
c = closes[j]
F1, D1, t1 = plain_terms(EX, c.spy - plain_dividends(c.day, EX)[0][2], c.curve, tr.XX_EXPIRY)
known = [x for x in HISTORY if x[0] <= c.day]
pv = sum(a * plain_df(c.curve, (pay - EX).days / 365) for ex, pay, a in plain_dividends(c.day, tr.XX_EXPIRY) if ex > EX)
F1 = (c.spy - plain_dividends(c.day, EX)[0][2] - pv) / D1
check("valued at the next session, the close before an ex-date takes the dividend off SPY (1e-8)",
      abs(nxt.X[j] / 100 - bisect_vol(c.mark, F1, tr.XX_STRIKE, D1, t1)) < 1e-8 and np.all(np.isfinite(nxt.X)))

# 4. The words. The moves are planted, large days apart, so that each sample holds enough of them. (First run: the calm
#    days followed a sine that happened to line up with the large days, which planted a small D01 in check 7; random now.)
moves = np.concatenate([[0.0], 0.2 * np.random.default_rng(4).standard_normal(len(DAYS) - 1)])
moves[[4, 11, 16, 21, 24, 33, 37, 44]] = [-1.5, 1.4, -2.0, -1.2, 1.6, -1.8, 1.1, 2.0]


def word_of(vendor, noise=0.0, seed=3):
    cl, rd, _ = world(seed=seed, moves=moves, vol_beta=0.4, vol_noise=0.02, quote_noise=noise, vendor=vendor)
    fr = tr.build(cl, rd)
    return tr.tracking_word(*(tr.interval(x) for x in tr.event_values(fr.r, tr.daily(fr, "gap"))))


def share(k):
    return lambda i, v: v[0] + k * (v[i] - v[0]) + 0.003


words = {"yesterday's vol": word_of(lambda i, v: v[max(i - 1, 0)]), "half the move": word_of(share(0.5)),
         "1.6 times the move": word_of(share(1.6)), "the listed vol": word_of(share(1.0), noise=0.05)}
check("planted vendors get the right words", words == {"yesterday's vol": "slower", "half the move": "flatter",
                                                       "1.6 times the move": "steeper", "the listed vol": tr.NO_WORD}, words)
over = word_of(lambda i, v: v[i] + 0.8 * (v[i] - v[max(i - 1, 0)]))
check("a vendor that moves too far and comes back the next day 'overshoots'", over == "overshoots", over)
iv = types.SimpleNamespace
check("fewer than 5 large days decide no word", tr.tracking_word(*[tr.interval([-1.0, -1.1, -0.9, -1.0])] * 3) == tr.NO_WORD)
check("both words are said when both hold", tr.tracking_word(iv(lo=-3, hi=-2), iv(lo=.1, hi=.2), iv(lo=-2, hi=-1))
      == "flatter and slower")
check("the signs behind a word are checked on point estimates", tr.signs_hold("slower", (-1, 1, 5))
      and not tr.signs_hold("slower", (-1, -1, 5)) and not tr.signs_hold("flatter", (-1, 0, 1))
      and tr.signs_hold(tr.NO_WORD, (0, 0, 0)))

# 5. and 6. Many made-up samples on the real calendar gaps (the design's calibration): gap innovations that grow with the
#    move, quote noise, a planted effect on the day and its reversal. All in points; pairs of usable closes only.
LISTED_DAYS = nyse.sessions(date(2026, 10, 19), date(2026, 12, 21))
usable = np.array([d not in GONE for d in LISTED_DAYS])
pair = usable[1:] & usable[:-1]
check("the calendar pattern has 40 closes and 34 one-session changes", usable.sum() == 40 and pair.sum() == 34)


def many(runs, seed, day0=0.0, back=0.0, noise=0.08):
    g = np.random.default_rng(seed)
    n = len(LISTED_DAYS)
    R = 1.15 * g.standard_t(4, (runs, n - 1)) / math.sqrt(2.0)
    big = np.where(np.abs(R) >= 1.0, np.sign(R), 0.0)
    effect = day0 * big
    effect[:, 1:] -= back * big[:, :-1]
    Y = effect + 0.08 * (1 + 0.6 * np.abs(R)) * g.standard_normal(R.shape) + np.diff(noise * g.standard_normal((runs, n)))
    return R, np.where(pair, Y, np.nan), np.where(pair, effect, np.nan)


R, Y, _ = many(2000, 20261225)
cnt, mean, hw = tr.event_intervals_many(R, Y)
got = [tr.tracking_word(*(iv(lo=mean[k, j] - hw[k, j], hi=mean[k, j] + hw[k, j]) for j in range(3))) for k in range(2000)]
false = float(np.mean([g != tr.NO_WORD for g in got]))
check(f"a vendor with no bias and noisy quotes gets a word in at most 12% of 2,000 samples ({false:.1%})", false <= 0.12)
one = [tr.interval(x) for x in tr.event_values(R[7], Y[7])]
check("the fast sampler equals the one-sample statistics (1e-12)",
      all(abs(one[j].mean - mean[7, j]) < 1e-12 and abs(one[j].half - hw[7, j]) < 1e-12 and one[j].n == cnt[7, j]
          for j in range(3)))
cover = {}
for name, a in (("no effect", (0.0, 0.0)), ("flatter", (-0.2, 0.0)), ("slower", (-0.2, -0.2))):
    R, Y, E = many(4000, 11, *a)
    n1, m1, h1 = tr.event_intervals_many(R, Y)
    E = np.where(np.isfinite(Y), E, np.nan)
    _, m0, _ = tr.event_intervals_many(R, E)
    for j, label in enumerate(("D0", "D1", "D01")):
        ok = n1[:, j] >= 5
        cover[f"{name} {label}"] = round(float(np.mean(np.abs(m1 - m0)[ok, j] <= h1[ok, j])), 3)
check(f"the 90% intervals cover the truth in 87% to 96% of samples ({cover})", all(.87 <= v <= .96 for v in cover.values()))

# 7. The premium.


def reversal(**kw):
    cl, rd, _ = world(seed=5, moves=moves, **kw)
    fr = tr.build(cl, rd)
    return tr.reverses(*(tr.interval(x) for x in tr.event_values(fr.r, tr.daily(fr, "premium"))))


check("a stale market price gives a premium that reverses", reversal(stale=0.5))
check("a constant premium does not reverse", not reversal())

# 8. The ladder, on a fund that is marked by full repricing at one constant vol.
flat = [0.166] * len(DAYS)
cl8, rd8, _ = world(seed=8, vendor=lambda i, v: 0.166)
f8 = tr.build(cl8, rd8)
e8 = tr.ladder_errors(f8)
check("NAV made by full repricing: rung 4 is exact (1e-9 % of NAV), the ex-date included",
      np.nanmax(np.abs(e8[4])) < 1e-7 and np.isfinite(e8[4][1:]).all(), np.nanmax(np.abs(e8[4])))
f1 = tr.build(closes, readings)
check("rung 7 is an identity for any marks", np.nanmax(np.abs(tr.ladder_errors(f1)[7])) < 1e-7)
k = 20
F0, D0_, t0_ = plain_terms(DAYS[k - 1], cl8[k - 1].spy, cl8[k - 1].curve, tr.XX_EXPIRY)


def at_spy(s, day=DAYS[k - 1], curve=cl8[k - 1].curve):
    a, b, c_ = plain_terms(day, s, curve, tr.XX_EXPIRY)
    return black(a, tr.XX_STRIKE, b, c_, 0.166)


S0, S1 = cl8[k - 1].spy, cl8[k].spy
delta = (at_spy(S0 + 0.01) - at_spy(S0 - 0.01)) / 0.02
want = 100 * 0.48 * (cl8[k].mark - cl8[k - 1].mark - delta * (S1 - S0)) / cl8[k - 1].nav
check("rung 1 misses by the convexity and time that a finite-difference delta leaves (1e-6 % of NAV)",
      abs(e8[1][k] - want) < 1e-6 and abs(want) > 1e-3, (e8[1][k], want))
calm = np.where(np.arange(len(DAYS)) % 2 == 0, 0.05, -0.05)
cl9, rd9, _ = world(moves=calm, vendor=lambda i, v: 0.166)
e9 = tr.ladder_errors(tr.build(cl9, rd9))
x = DAYS.index(EX)
# The amount paid (2.30) beats the projection (1.92), so the model lifts every later dividend: an effect that rung 4 holds
# and rung 3 cannot. (First run: the judge asked for an error near 0 and forgot this; its size now comes from the plain
# dividend projections before and after the ex-date.)
f9 = tr.build(cl9, rd9)
later_pv = [sum(a_ * plain_df(cl9[x].curve, (pay - EX).days / 365) for ex_, pay, a_ in plain_dividends(d_, tr.XX_EXPIRY)
                if ex_ > EX) for d_ in (DAYS[x - 1], EX)]
lift = -100 * 0.48 * f9.delta[x] * (later_pv[1] - later_pv[0]) / cl9[x - 1].nav
check(f"rung 3 handles the ex-date: {e9[3][x]:+.3f}% of NAV on a calm ex-date is the lifted projection ({lift:+.3f}%); "
      f"without the dividend it would be {e9[2][x]:+.3f}%", abs(e9[3][x] - lift) < 0.03 and abs(e9[2][x] - lift) > 1.0)
check("... and is close on every calm day", np.nanmax(np.abs(np.delete(e9[3], x))) < 0.02, np.nanmax(np.abs(e9[3])))
h = tr.helps([0.1, -0.1, 0.2], [1.0, -1.0, 2.0]), tr.helps([0.1, 0.1, 3.0], [1.0, 1.0, 3.5])
check("'helps' needs the lower RMSE in the base and in every leave-one-out sample",
      h[0] == (True, True) and tr.helps([0.0, 2.0], [1.5, 1.0]) == (False, False)
      and tr.helps([0.0, 2.0, 2.0], [3.0, 1.0, 1.0]) == (True, False), h)

# 9. What each holder got.
a, b = f1.at(date(2026, 10, 30)), f1.at(date(2026, 12, 21))
m = tr.multiples(f1, a, b, 0.012, 0.02, HISTORY)
steps, total = tr.bridge(f1, a, b, 0.012, 0.02)
check("the bridge adds up to the total (1e-12), which is the last holder's log return",
      abs(sum(v for _, v in steps) - total) < 1e-12
      and abs(total - math.log(m["XX after half the spread each way"])) < 1e-12)
q0, q1 = readings[DAYS[a]][0].quotes[10000], readings[DAYS[b]][0].quotes[10000]
check("the listed call is bought at the ask and sold at the bid", abs(m["listed call, buy at ask, sell at bid"] - q1[0] / q0[1])
      < 1e-12 and m["listed call, buy at ask, sell at bid"] < m["listed call at mid"])
check("SPY's return holds the dividend, reinvested on the ex-date", abs(m["SPY with dividends"] - closes[b].spy / closes[a].spy
                                                                       * (1 + 2.30 / closes[f1.at(EX)].spy)) < 1e-12)
check("one contract is about 2,093 shares at a ratio of 10.045", abs(tr.shares_per_contract(RHO0) - 2092.7) < 0.1)
d5 = tr.span_differences(f1, 5)
loop = [100 * (closes[i + 5].nav / closes[i].nav - sum(readings[DAYS[i + 5]][0].quotes[10000]) / sum(readings[DAYS[i]][0].quotes[10000]))
        for i in range(len(DAYS) - 5) if DAYS[i] in readings and DAYS[i + 5] in readings]
check("the 5-session differences equal a plain loop", len(d5) == len(loop) and np.allclose(d5, loop, atol=1e-10))

# 10. The filters.


def reply(quotes, mode="delayed_streaming_900"):
    data = {s: {"bid": b_, "ask": a_, "close": None, "update_mode": mode} for s, (b_, a_) in quotes.items()}
    data["SP:SPX"] = data["AMEX:SPY"] = {"bid": None, "ask": None, "close": 7000.0, "update_mode": "streaming"}
    return json.dumps({"success": True, "data": data})


def utc(h, mi, s=0):                                             # a New York clock time on 2026-11-11 (UTC-5)
    return datetime(2026, 11, 11, h + 5, mi, s, tzinfo=timezone.utc)


TEN, NINE = listed.option_symbol(10000), listed.option_symbol(9500)
good = reply({TEN: (300.0, 310.0), NINE: (0.0, 480.0), strips.option_symbol("281215", 10000): (90.0, 92.0)})
day_, r_ = tr.read_reply(good, utc(16, 20), tr.CHAIN)
check("a good reply is read, and an unusable 9,500 quote only loses that strike",
      day_ == date(2026, 11, 11) and r_.quotes == {10000: (300.0, 310.0)})
check("the strips reply also gives the Dec-2028 call", tr.read_reply(good, utc(16, 28), tr.STRIPS)[1].short == (90.0, 92.0))
no_long = reply({TEN: (0.0, 480.0), strips.option_symbol("281215", 10000): (90.0, 92.0)})
day_, r_ = tr.read_short(no_long, utc(16, 28))
check("the Dec-2028 call is read alone where the Dec-2029 call has no bid", day_ == date(2026, 11, 11)
      and (r_.source, r_.short, r_.quotes) == (tr.SHORT, (90.0, 92.0), {}) and r_.market_time.minute == 13)
raises("... and by the same clock rule", lambda: tr.read_short(no_long, utc(16, 31, 52)), "16:16:52")
raises("... and not without a quote", lambda: tr.read_short(reply({TEN: (300.0, 310.0)}), utc(16, 28)), "Dec-2028")
raises("a quote of 16:16:52 is refused", lambda: tr.read_reply(good, utc(16, 31, 52), tr.STRIPS), "16:16:52")
raises("a quote before 16:00 is refused", lambda: tr.read_reply(good, utc(16, 14, 59), tr.CHAIN), "15:59:59")
raises("a zero ask is refused", lambda: tr.read_reply(reply({TEN: (300.0, 0.0)}), utc(16, 20), tr.CHAIN), "two-sided")
raises("a crossed quote is refused", lambda: tr.read_reply(reply({TEN: (310.0, 300.0)}), utc(16, 20), tr.CHAIN), "two-sided")
raises("a wrong expiry is refused", lambda: tr.read_reply(reply({"OPRA:SPX281215C10000.0": (90.0, 92.0)}), utc(16, 20),
                                                          tr.CHAIN), "10,000 call")
raises("an unknown feed delay is refused", lambda: tr.read_reply(reply({TEN: (300.0, 310.0)}, None), utc(16, 20), tr.CHAIN),
       "feed delay")
c0, rr = closes[15], readings[DAYS[15]]
check("the chain reading wins over the strips; the late case turns that round",
      tr.pick(c0, rr[::-1]).source == tr.CHAIN and tr.pick(c0, rr, replace(tr.BASE, late=True)).source == tr.STRIPS)
bad = replace(rr[0], quotes={10000: (1e-9, 1e6)})
check("a quote whose vols do not solve does not count", tr.pick(c0, [bad, rr[1]]).source == tr.STRIPS
      and tr.pick(c0, [bad]) is None)
raises("closes with a missing session are refused", lambda: tr.build(closes[:3] + closes[4:], readings), "consecutive")
dropped = tr.build(closes, readings, replace(tr.BASE, drop=(DAYS[12],)))
check("a dropped close leaves no value and no change on either side", not np.isfinite(dropped.g[12])
      and not np.isfinite(tr.daily(dropped, "premium")[12:14]).any() and np.isfinite(dropped.g[13])
      and not np.isfinite(tr.ladder_errors(dropped)[1][12:14]).any())

# 11. No look-ahead.
cut = 30
later = [replace(c_, spy=c_.spy * 1.1, spx=c_.spx * 1.1, mark=c_.mark * 1.2, nav=c_.nav * 1.2, market=9.0) if i_ > cut else c_
         for i_, c_ in enumerate(closes)]
later = [replace(c_, history=HISTORY[:4] + ((EX, 9.0),), late=c_.late if i_ <= cut else tuple((m_, 1.2 * s_) for m_, s_ in c_.late))
         for i_, c_ in enumerate(later)]
rd_later = {d: ([replace(r, quotes={k_: (u * 1.3, v * 1.3) for k_, (u, v) in r.quotes.items()},
                         short=r.short and tuple(1.3 * u for u in r.short)) for r in rs]
                if d > DAYS[cut] else rs) for d, rs in readings.items()}
same = True
for case in (tr.BASE, replace(tr.BASE, term=True), replace(tr.BASE, next_session=True), replace(tr.BASE, continuous=True),
             replace(tr.BASE, mark_clock=True, quote_clock=True, max_half=0.5)):
    u, v = tr.build(closes, readings, case), tr.build(later, rd_later, case)
    same &= all(np.array_equal(u.col[c_][:cut + 1], v.col[c_][:cut + 1], equal_nan=True) for c_ in u.col)
    same &= all(np.array_equal(p[:cut + 1], q[:cut + 1], equal_nan=True) for p, q in
                zip(tr.ladder_errors(u).values(), tr.ladder_errors(v).values()))
check("changes to prices, quotes and dividends after a close leave every value at that close unchanged", same)

# 12. The second route.
worst = 0.0
for i, c in enumerate(closes):
    X2 = bisect_vol(c.mark, *plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)[:1], tr.XX_STRIKE,
                    *plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)[1:])
    worst = max(worst, abs(X2 - f1.X[i] / 100))
    if c.day in readings:
        rho = c.spx / (c.spy - plain_accrued(c.day))
        F, DF, tau = plain_terms(c.day, c.spy, c.curve, tr.LISTED_EXPIRY)
        v = {K: [bisect_vol(p / rho, F, K / rho, DF, tau) for p in readings[c.day][0].quotes[K]] for K in (9500, 10000)}
        w = math.log(tr.XX_STRIKE * rho / 9500) / math.log(10000 / 9500)
        lo, hi = (v[9500][s] + w * (v[10000][s] - v[9500][s]) for s in (0, 1))
        worst = max(worst, abs(lo - f1.L_bid[i] / 100), abs(hi - f1.L_ask[i] / 100), abs((hi - lo) / 2 - f1.h[i] / 100))
check(f"a second route with plain loops and a bisection solver agrees to 1e-8 (worst {worst:.1e})", worst < 1e-8)
cl12, rd12, L12 = world(seed=6, vendor=lambda i, v: v[i] + 0.002 * (i % 3), vol_noise=0.1)     # a gap that moves
f12 = tr.build(cl12, rd12)
hand = []
for i in range(1, len(DAYS)):
    c = cl12[i]
    F, DF, tau = plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)
    kept = black(F, tr.XX_STRIKE, DF, tau, L12[i - 1] + 0.002 * ((i - 1) % 3) + L12[i] - L12[i - 1])
    hand.append(48 * (c.mark - kept) / cl12[i - 1].nav if DAYS[i] in rd12 and DAYS[i - 1] in rd12 else math.nan)
check("the NAV effect equals the hand calculation (1e-8)", np.allclose(tr.daily(f12, "nav_effect")[1:], hand, atol=1e-8, rtol=0,
                                                                      equal_nan=True) and np.nanmax(np.abs(hand)) > 1)
rng = np.random.default_rng(2)
rr_, y_ = rng.normal(0, 1.3, 60), rng.normal(0, 1, 60)
y_[[5, 17]] = np.nan
lists = {side: ([], [], []) for side in (0, -1, 1)}
for t in range(60):
    if abs(rr_[t]) < 1.0:
        continue
    sg = 1 if rr_[t] > 0 else -1
    n0, n1_ = y_[t], y_[t + 1] if t < 59 else math.nan
    for side in (0, sg):
        for lst, val in zip(lists[side], (sg * n0, sg * n1_, sg * (n0 + n1_))):
            if val == val:
                lst.append(val)
ok = True
for side, (l0, l1, l01) in lists.items():
    for got_, want_ in zip(tr.event_values(rr_, y_, 1.0, side), (l0, l1, l01)):
        ok &= np.allclose(got_, want_)
        s = tr.interval(got_)
        half = sps.t.ppf(0.95, len(want_) - 1) * statistics.stdev(want_) / math.sqrt(len(want_))
        loo = [statistics.fmean(want_[:q] + want_[q + 1:]) for q in range(len(want_))]
        ok &= np.allclose((s.mean, s.half, s.loo_lo, s.loo_hi), (statistics.fmean(want_), half, min(loo), max(loo)))
        ok &= (s.up, s.down) == (sum(v > 0 for v in want_), sum(v < 0 for v in want_))
check("event values, t intervals, leave-one-out ranges and sign counts equal plain loops", ok)
walk = np.cumsum(rng.standard_normal(200_000))
check("the wander ratio is about 1 for noise and sqrt(10) for a random walk",
      abs(tr.wander(rng.standard_normal(200_000)) - 1) < 0.02 and abs(tr.wander(walk) - math.sqrt(10)) < 0.1)
g_ = types.SimpleNamespace(g=np.array([0.0, 0.1, 0.2, 5.0, np.nan]), h=np.array([0.16, 0.16, 0.16, 0.16, np.nan]))
check("the inside-the-quote share counts closes within the median half-spread of the median gap", tr.inside_quote(g_) == 0.75)

# The vendor's index level: deep calls priced on SPY plus a planted 0.1% error on one close.
deep = {}
for i, c in enumerate(closes):
    s = c.spy * (1.001 if i == 9 else 1.0)
    deep[c.day] = {(K, E): s - sum(a_ * plain_df(c.curve, (pay - c.day).days / 365) for _, pay, a_ in plain_dividends(c.day, E))
                   - K * plain_df(c.curve, (E - c.day).days / 365) for K, E in ((5.0, date(2026, 12, 31)), (50.0, date(2027, 6, 18)))}
lev = tr.vendor_level_error(closes, deep)
check("a planted 0.1% error in the vendor's index level comes back, and the rest reads 0",
      abs(lev[9] - 0.1 * closes[9].spy / closes[8].spy) < 1e-9 and abs(lev[10] + 0.1) < 1e-9
      and np.nanmax(np.abs(np.delete(lev, [9, 10]))) < 1e-9, lev[8:12])

# 15. The clock.
cl15, rd15, L15 = world(seed=9, vol_noise=0.1, clock=True)
own_time = tr.build(cl15, rd15, replace(tr.BASE, mark_clock=True, quote_clock=True))
at_close = tr.build(cl15, rd15)
check("marks struck 15 minutes after the close and quotes at 16:05 give back the planted vols in the clock case (1e-9)",
      np.nanmax(np.abs(own_time.X - 100 * L15)) < 1e-7 and np.nanmax(np.abs(own_time.L - 100 * L15)) < 1e-7
      and np.isfinite(own_time.g).sum() == 40, np.nanmax(np.abs(own_time.X - 100 * L15)))
check("break case: read at the close, the same marks are off by more than 0.05 points",
      np.nanmax(np.abs(at_close.X - 100 * L15)) > 0.05 and np.nanmax(np.abs(at_close.L - 100 * L15)) > 0.02,
      np.nanmax(np.abs(at_close.X - 100 * L15)))
direct = [0.48 * black(*plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)[:1], tr.XX_STRIKE,
                       *plain_terms(c.day, c.spy, c.curve, tr.XX_EXPIRY)[1:], L15[i]) + 0.22 for i, c in enumerate(cl15)]
back = tr.nav_at_close(at_close, own_time)
check("NAV moved back to the close equals a direct repricing (1e-7)", np.max(np.abs(back - direct)) < 1e-7
      and np.max(np.abs(at_close.nav - direct)) > 0.05, np.max(np.abs(back - direct)))
gone_late = [replace(c, late=()) if i in (7, 20) else c for i, c in enumerate(cl15)]
hole = tr.build(gone_late, rd15, replace(tr.BASE, mark_clock=True))
check("a close without a later price has no value in the clock case, and no change on either side",
      np.isnan(hole.X[[7, 20]]).all() and np.isfinite(hole.X).sum() == len(DAYS) - 2
      and np.isnan(tr.ladder_errors(hole)[4][[7, 8, 20, 21]]).all() and np.isfinite(tr.ladder_errors(hole)[4]).sum() == len(DAYS) - 5)

# 16. The second benchmark, the width cap, runs of large days, end dates.
S_true = np.array([100 * (v + 0.165 * math.log(tr.XX_STRIKE * RHO0 / 10000.0) - 0.005) for v in L])
check("the Dec-2028 mid vol comes back (1e-9), with its half-spread, and gap28 is the mark less it",
      np.nanmax(np.abs(f1.S - S_true)) < 1e-7 and np.isfinite(f1.S).sum() == 40 and np.nanmin(f1.S_h) > 0
      and np.array_equal(f1.g28, f1.X - f1.S, equal_nan=True), np.nanmax(np.abs(f1.S - S_true)))
wide_day = DAYS[15]
rd_wide = dict(readings)
rd_wide[wide_day] = [replace(r, quotes={k_: (0.5 * (u + v) * 0.8, 0.5 * (u + v) * 1.2) for k_, (u, v) in r.quotes.items()})
                     for r in readings[wide_day]]
loose, capped = tr.build(closes, rd_wide), tr.build(closes, rd_wide, replace(tr.BASE, max_half=1.0))
check("the width cap drops the one wide close and nothing else", loose.h[15] > 1.0 and np.isnan(capped.g[15])
      and np.isnan(capped.bid[15]) and np.isfinite(capped.g).sum() == 39 and np.nanmax(capped.h) < 1.0
      and np.array_equal(np.delete(capped.g, 15), np.delete(loose.g, 15), equal_nan=True))
runs_want = []
for shift in ((0,), (1,), (0, 1)):
    groups, last = [], None
    for t in range(60):
        vals = [y_[t + s_] if t + s_ < 60 else math.nan for s_ in shift]
        if abs(rr_[t]) < 1.0 or any(v != v for v in vals):
            continue
        if last is None or t > last + 1:
            groups.append([])
        groups[-1].append((1 if rr_[t] > 0 else -1) * sum(vals))
        last = t
    flat_ = [v for q in groups for v in q]
    mu, k_ = statistics.fmean(flat_), len(groups)
    se_ = math.sqrt(k_ / (k_ - 1) * sum((sum(q) - mu * len(q)) ** 2 for q in groups)) / len(flat_)
    runs_want.append((mu, sps.t.ppf(0.95, k_ - 1) * se_, k_))
check("intervals with one cluster per run of large days equal plain loops", np.allclose(tr.run_interval(rr_, y_), runs_want)
      and runs_want[0][2] < len(lists[0][0]), (tr.run_interval(rr_, y_), runs_want))
i0_ = DAYS.index(date(2026, 10, 19))
mid_ = {i: sum(readings[d][0].quotes[10000]) / 2 for i, d in enumerate(DAYS) if d in readings}
loop = [100 * (closes[i].nav / closes[i0_].nav - mid_[i] / mid_[i0_]) for i in range(i0_ + 5, len(DAYS)) if i in mid_]
check("the end-date differences equal a plain loop", np.allclose(tr.end_dates(f1, date(2026, 10, 19)), loop, atol=1e-10)
      and len(loop) == tr.end_dates(f1, date(2026, 10, 19)).size)

# 17. What the rules can see. Moves in runs like those of a sell-off, quote widths with a long tail.
hard = np.full(len(DAYS), 0.3)
hard[[4, 8, 12, 15, 19, 23, 24, 25, 29, 33, 38, 39, 40, 41, 42]] = [-1.2, 1.1, -1.6, -1.1, 1.3, -1.4, 2.0, -2.2, -1.1, -1.9, 1.5, -1.2,
                                                                    -1.7, 2.1, 1.2]
width = 0.4 * np.exp(0.6 * np.random.default_rng(17).standard_normal(len(DAYS)))
width[[i for i, d in enumerate(DAYS) if d in GONE or d < date(2026, 10, 19)]] = np.nan
cov, wrong = tr.coverage(hard, width)
check(f"harder pattern: coverage 85% to 96% ({cov}), a false word in at most 12% ({wrong:.1%})",
      all(.85 <= v <= .96 for v in cov) and wrong <= 0.12)
slow_rng, hit, false_ = np.random.default_rng(99), np.zeros(3), 0
for _ in range(3000):
    G_ = slow_rng.standard_normal(len(DAYS)) * 0.25 * width + np.cumsum(0.05 * slow_rng.standard_normal(len(DAYS)))
    ivs = [tr.interval(v) for v in tr.event_values(hard, np.concatenate([[np.nan], np.diff(G_)]))]
    hit += [abs(v.mean) <= v.half for v in ivs]
    false_ += tr.tracking_word(*ivs) != tr.NO_WORD
check("... and one sample at a time gives the same rates (within 2 points)", np.max(np.abs(hit / 3000 - cov)) < 0.02
      and abs(false_ / 3000 - wrong) < 0.02, (hit / 3000, false_ / 3000))
have_ = np.isfinite(width)[3:]
power = [tr.wander_power(have_, w_, 0.25) for w_ in (0.0, 0.1, 0.25)]
hits = 0
for _ in range(3000):
    G_ = np.cumsum(0.1 * slow_rng.standard_normal(have_.size)) + math.sqrt((0.25 ** 2 - 0.1 ** 2) / 2) * slow_rng.standard_normal(have_.size)
    hits += tr.wander(np.where(have_, G_, np.nan)) > 1.8
check(f"the wander rule never sees pure noise, nearly always a pure walk, and seldom a walk behind noise ({power})",
      power[0] < 0.01 and power[2] > 0.85 and abs(power[1] - hits / 3000) < 0.03 and power[1] < 0.5, hits / 3000)

# 13. The firewall, and the whole report on the made-up world.
script = ROOT / "scripts" / "xx_vs_listed_study.py"
src = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "definedtarget" / "tracking.py", script)}
for name, text in src.items():
    check(f"{name} imports no verdict code and names no frozen test function",
          not re.search(r"t_h\d|import verdicts|from \.?verdicts|verdicts\.", text)
          and not re.search(r"\bH(?:[1-9]|1\d|2[01])\b(?!15)", re.sub(r"F\d+", "", text)))
spec = importlib.util.spec_from_file_location("xx_vs_listed_study", script)
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    study.report(dict(closes=closes, readings=readings, refused=0, deep=deep, spreads={d: 0.012 for d in DAYS},
                      dividends=HISTORY))
out = buf.getvalue()
check("the study's report runs on the made-up world and starts with its label", out.startswith("Exploratory. One sell-off")
      and "Listed closes used: 40 of 45" in out and "One-session listed changes: 34" in out, out[:400])
check("the first run's protocol is unchanged in the script, and the output prints both fingerprints",
      hashlib.sha256(study.PROTOCOL.encode()).hexdigest() == "2a500f1856a3524ec6d8c2557ff17ac5c2fff69dad14f8519704118db73ca36c"
      and study.PROTOCOL + "\n" + study.LATER == study.__doc__ and study.digest(study.PROTOCOL) in out and study.digest(study.LATER) in out)
check("every section added after the look is in the output", all(f"After the look {x_}" in out for x_ in "ABCD")
      and "against the Dec-2028 call" in out)
check("no equal-exposure dollars, and no vol change of one side alone", not re.search(r"dollars|the listed vol [+-]|XX's vol [+-]", out))
study._load, kept_load = (lambda: study_parse._CAPTURED_BY[0]), study._load
from definedtarget.forward import parse as study_parse  # noqa: E402
check("the inputs are read as of the end of a fixed UTC day (never a clock time of the author's work)", study.load() == study.CUTOFF and study_parse._CAPTURED_BY[0] is None
      and study.CUTOFF == "2026-12-24T23:59:59Z")
study._load = kept_load


def stamp(y, mo, d_, h_, mi):                                    # UTC seconds
    return int(datetime(y, mo, d_, h_, mi, tzinfo=timezone.utc).timestamp())


bars = json.dumps({"bars": {"t": [stamp(2026, 10, 23, 19, 55), stamp(2026, 10, 23, 20, 0), stamp(2026, 10, 23, 20, 15), stamp(2026, 10, 23, 21, 5),
                                  stamp(2026, 11, 27, 18, 0), stamp(2026, 11, 27, 21, 0), stamp(2026, 12, 1, 21, 15)],
                            "o": [1, 2, 3, 4, 5, 6, 7]}})
check("later prices: New York time in summer and winter, one hour after the close, the early close of 11-27",
      study.late_prices(bars, {date(2026, 10, 23), date(2026, 11, 27), date(2026, 12, 1)})
      == {date(2026, 10, 23): ((0, 2.0), (15, 3.0)), date(2026, 11, 27): ((0, 5.0),), date(2026, 12, 1): ((15, 7.0),)})
check("the output holds neither 'pass' nor 'fail'", not re.search("pass|fail", out, re.I))
check("the output holds no daily series (no line starts with a date)", not re.search(r"^\|? ?2026-", out, re.M))


# 14. Mutations.
def battery(mod):
    """Names of the planted checks that a version of tracking.py breaks (a crash counts)."""
    broken = []

    def expect(name, fn):
        try:
            if not fn():
                broken.append(name)
        except Exception:  # noqa: BLE001 - a mutant may crash; that is a catch
            broken.append(name)

    fr = mod.build(closes, readings)
    er = mod.ladder_errors(fr)
    fr8 = mod.build(cl8, rd8)
    er8 = mod.ladder_errors(fr8)
    er9 = mod.ladder_errors(mod.build(cl9, rd9))
    r3 = np.array([0.1, -2.0, 0.3, 1.0, 0.2, 0.1])
    y3 = np.array([np.nan, -0.5, 0.2, 0.4, -0.1, 7.0])
    expect("gap", lambda: np.nanmax(np.abs(fr.g - 0.40)) < 1e-6 and np.isfinite(fr.g).sum() == 40)
    expect("events", lambda: [list(v) for v in mod.event_values(r3, y3)] == [[0.5, 0.4], [-0.2, -0.1], [0.3, 0.4 - 0.1]])
    expect("rung 1", lambda: abs(er8[1][k] - want) < 1e-6)
    expect("rung 2", lambda: abs(er8[1][k] - er8[2][k] - 50 * 0.48 * fr8.gamma[k - 1] * (S1 - S0) ** 2 / cl8[k - 1].nav) < 1e-9)
    expect("rung 3", lambda: np.nanmax(np.abs(np.delete(er9[3], x))) < 0.02 and abs(er9[3][x] - lift) < 0.03)
    expect("rung 4", lambda: np.nanmax(np.abs(er8[4])) < 1e-7)
    expect("rung 6", lambda: np.nanmax(np.abs(er[6])) < 1e-6)
    expect("rung 8", lambda: np.nanmax(np.abs(er[8])) < 1e-6 and np.isfinite(er[8]).sum() == 34)
    expect("Dec-2028", lambda: np.nanmax(np.abs(fr.S - S_true)) < 1e-6)
    ck = mod.build(cl15, rd15, mod.replace(mod.BASE, mark_clock=True, quote_clock=True))
    expect("clock", lambda: np.nanmax(np.abs(ck.X - 100 * L15)) < 1e-6 and np.nanmax(np.abs(ck.L - 100 * L15)) < 1e-6)
    expect("NAV at the close", lambda: np.max(np.abs(mod.nav_at_close(mod.build(cl15, rd15), ck) - direct)) < 1e-6)
    expect("cap", lambda: np.isfinite(mod.build(closes, rd_wide, mod.replace(mod.BASE, max_half=1.0)).g).sum() == 39)
    expect("runs", lambda: np.allclose(mod.run_interval(rr_, y_), runs_want))
    expect("NAV effect", lambda: np.allclose(mod.daily(mod.build(cl12, rd12), "nav_effect")[1:], hand, atol=1e-8, rtol=0, equal_nan=True))
    mm = mod.multiples(fr, a, b, 0.012, 0.02, HISTORY)
    expect("holders", lambda: all(abs(mm[key] - m[key]) < 1e-12 for key in m))
    expect("bridge", lambda: abs(sum(v for _, v in mod.bridge(fr, a, b, .012, .02)[0]) - total) < 1e-12)
    expect("level", lambda: np.allclose(mod.vendor_level_error(closes, deep), lev, equal_nan=True, atol=1e-10))
    return broken


m = tr.multiples(f1, a, b, 0.012, 0.02, HISTORY)
check("the battery finds nothing in the real module", battery(tr) == [], battery(tr))
MUTANTS = {
    "flipped event sign": ("np.sign(r), 0.0)", "-np.sign(r), 0.0)"),
    "same-day elasticity": ("p1 = f.delta[i0] * dS", "p1 = f.delta[i1] * dS"),
    "dropped dividend in the ladder": ("          + f.delta[i0] * float(np.sum(f.ex_div[i0 + 1:i1 + 1])))", "          )"),
    "dropped accrued dividend": ("a = 0.0 if case.plain_ratio or case.continuous else", "a = 0.0 *"),
    "ask used for a sale": ("f.bid[i1] / f.ask[i0]", "f.ask[i1] / f.ask[i0]"),
    "quotes one day late": ("got = readings.get(x.day, ())", "got = readings.get(nyse.previous_session(x.day), ())"),
    "D1 on the same day": ("nxt = np.concatenate([y[1:], [np.nan]])", "nxt = y"),
    "flipped gap": ('c["g"] = c["X"] - c["L"]', 'c["g"] = c["L"] - c["X"]'),
    "strike line turned round": ("a + w * (b - a) for a, b", "b + w * (a - b) for a, b"),
    "gamma without its half": ("p2 = p1 + 0.5 *", "p2 = p1 + 1.0 *"),
    "one day of time over a weekend": ("(f.days[i1] - f.days[i0]).days", "1"),
    "old vol replaced by the new": ("vols = {4: f.X[i0],", "vols = {4: f.X[i1] + 0.01,"),
    "listed vol change flipped": ("6: f.X[i0] + f.L[i1] - f.L[i0]", "6: f.X[i0] - f.L[i1] + f.L[i0]"),
    "the full spread each way": ("(1 - spread1 / 2)", "(1 - spread1)"),
    "threshold above, not at": ("np.abs(r) >= threshold", "np.abs(r) > threshold"),
    "NAV effect over the new NAV": ("reprice(f, i1, vol)) / f.nav[i0]", "reprice(f, i1, vol)) / f.nav[i1]"),
    "rung 8 flipped": ("8: f.X[i0] + f.S[i1] - f.S[i0]", "8: f.X[i0] - f.S[i1] + f.S[i0]"),
    "the Dec-2028 call read as Dec-2029": ("r.short, case, SHORT_EXPIRY)", "r.short, case)"),
    "marks 5 minutes late": ("MARK_MINUTES = 15.0", "MARK_MINUTES = 20.0"),
    "quotes at the close in the clock case": ("spy_after(x, quote_minutes(r))", "spy_after(x, 0.0)"),
    "the index left behind": ("spx=close.spx * (spy - a) / (close.spy - a)", "spx=close.spx"),
    "NAV moved the wrong way": ("return base.nav - OPTIONS * (base.mark - back)", "return base.nav + OPTIONS * (base.mark - back)"),
    "the cap on the full spread": ("if 50.0 * (hi - lo) > case.max_half", "if 5.0 * (hi - lo) > case.max_half"),
    "runs that never join": ("np.diff(at) > 1", "np.diff(at) > 0"),
    "the vendor level without its strike": ("return price + strike * close.curve.df(tau)", "return price + strike"),
}
base_src = src["tracking.py"]
missed, absent = [], []
for name, (old, new) in MUTANTS.items():
    if base_src.count(old) != 1:
        absent.append(name)
        continue
    mod = types.ModuleType("definedtarget.tracking_mutant")
    mod.__package__, mod.__file__ = "definedtarget", tr.__file__
    code = base_src.replace(old, new).replace("@njit(cache=True)", "@njit")
    import sys
    sys.modules[mod.__name__] = mod                             # dataclasses look their module up by name
    try:
        exec(compile(code, tr.__file__, "exec"), mod.__dict__)  # noqa: S102 - our own source, one edit
        try:
            if not battery(mod):
                missed.append(name)
        except Exception:  # noqa: BLE001 - a mutant that cannot even build is caught
            pass
    finally:
        del sys.modules[mod.__name__]
check(f"every one of {len(MUTANTS)} source mutations is found and caught", not missed and not absent,
      f"missed {missed}; pattern absent {absent}")
