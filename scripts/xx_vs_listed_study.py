#!/usr/bin/env python3
"""XX against the listed 3-year call through one sell-off (exploratory; FINDINGS F27).

    py -I scripts\\xx_vs_listed_study.py [--counts]      From target_funds/. --counts: the sample sizes only.

Fixed before the first run on real data (2026-12-25). The run's manifest holds the SHA-256 of this text.

STATUS. Exploratory: one sell-off, about 40 closes. These closes also feed frozen hypotheses. The study changes no
band, convention or verdict, imports no verdict code, and never computes a statistic that a frozen test uses (no share
of closes in a test's band, no slope of a vol change on an index, no ratio of a NAV move to an elasticity move, no
median absolute premium). Known before the design: the dates 2026-10-30, 12-15 and 12-21 are turning points chosen
with hindsight; the NAV and the listed mid on those dates and the range of XX's vol were known, so the whole-fall
numbers are not blind. The daily statistics are.
PRIOR, from F11 and F12: the vendor's vol rose with SPY, and the listed call's vol rose in falls. Both predict that the
fund's mark moves more than the listed call on large days.

SAMPLE. Listed closes 2026-10-19 to 2026-12-21, from the saved TradingView replies: for each close the earliest reading
whose market time (read time less the feed's delay) is in [16:00, 16:15) New York and whose 10,000 Dec-2029 call has a
two-sided quote with a bid, mid and ask that all solve to a vol; the chain capture first, then the strips capture. A
missing close is never filled. NAV, marks and market prices: the issuer, 2026-10-14 to 2026-12-21, latest file
versions. SPY and S&P 500 closes: the issuer's reference closes (TradingView only on 2026-10-23 and 2026-10-29). Curve
and dividends: the package's base case. A large day moves the S&P 500 by 1.0% or more, close to close. Primary sample:
every one-session change, creation days and the ex-date included. Phases: before (to 10-30), fall (11-02 to 12-15),
rebound (12-16 to 12-21).

FORMULAS: definedtarget/tracking.py (accrued-dividend ratio, translated vol L, gap g = XX's vol - L, NAV effect of a
gap change, D0, D1, D01 signed by the index move, 90% t intervals, no interval below 5 days). Choices the design left
open: the line through the 9,500 and 10,000 vols is extended when XX's strike is a little above 10,000; the continuous-
dividend case uses the plain S&P/SPY ratio for the listed call; the slide of rung 5 uses the S&P's log return; cash per
share is NAV less 0.48 marks; the fund's spread at a close is the issuer's 30-day median in the first saved copy
stamped at or after 16:00 New York that day; the term slope of a close without a Dec-2028 quote is the latest one seen.

Q1 the mark against the listed call. "Tracks inside the quote" if |g - median g| is within the median half-spread on at
   least 90% of closes. "The gap wanders" if the RMS gap change over 10 sessions is above 1.8 times the 1-session RMS.
Q2 slower or flatter? D0, D1 and D01 of the gap change, falls and rises together (primary). Words (90% intervals):
   steeper = D0 above 0; overshoots = and D1 below 0; flatter = D0 below 0 and D01 below 0; slower = D0 below 0 and D1
   above 0; both words if both hold; otherwise "no difference this sample can show". "Limited by timing" if the 10,000
   vol moves by more than 0.10 points RMS between the chain and strips readings of one close (all closes, or the large
   days if there are 5 or more). The vendor's index level: SPY backed out of the issuer's SPY calls with strikes from 2
   to 100, daily change against SPY's, without the changes that end 12-16 to 12-18 (a frozen test uses them).
Q3 premium (market price / NAV - 1): level by day type, then D0, D1, D01 of its change. "Reverses" if D0 and D1 exclude
   0 with opposite signs and D01 includes 0. RMS premium over NAV against that over a listed-based NAV (0.48 calls at
   L + median g, plus cash), on the same closes.
Q4 the model ladder: errors = actual minus predicted NAV return, % of NAV. "The listed vol helps" only if rung 6 has a
   lower RMSE than rung 4 on the large listed days, in the base and in every leave-one-day-out sample.
Q5 what each holder got per $1; the bridge in log returns; equal exposure in dollars per listed contract. No
   commissions, no tax.
SENSITIVITIES, one change at a time: the plain ratio; +50 bp on both curves; the later reading; clean days only;
thresholds 0.75% and 1.5%; continuous dividends; without 10-23 and 10-29; a quadratic smile (9,000 to 11,000, 6 strikes
or more); XX valued at the next session; a term slope for the 20 extra days. A word stands only if the signs it rests
on hold in all of them; otherwise "not robust", with the case that breaks it.
HEADLINES: the median gap; the pooled D0 of Q2; the pooled D0 and D1 of the premium; the RMSE ladder; the bridge.
Prints aggregates only. The daily rows go to results/raw/ (git-ignored). Research, not investment advice.

===== AFTER THE LOOK (added 2026-12-25, after an independent review of the first run) =====
The text above this line is the protocol of the first run, unchanged; its SHA-256 is still the one that run printed. All
that follows was chosen with the results known, on the same sell-off. It can weaken a word of the protocol, not make one.
A. The Dec-2029 10,000 quote is often wide, and the protocol had no check of its width. New: the spread of the widths; the
   gap change without closes wider than a cap (1.4, 1.0, 0.75 and 0.60 points: all are shown); the large-day changes split
   at the median of the wider end; and the same statistics against the Dec-2028 10,000 call, which has tighter quotes and
   one year less to run (its vol should move more than a 3-year vol; no correction is made).
B. The clock. The SPY level inside the issuer's deep SPY calls fits SPY 15 minutes after the close, not the close. New:
   that comparison at several clock times (SPY 5-minute bars, extended session, from 2026-10-23); XX's mark solved with
   SPY 15 minutes after the close; the listed vol solved with the index at the quote's own time; NAV moved back to the
   close for the premium. On 2026-11-27 the market closed at 13:00.
C. Rung 8 of the ladder: rung 6 with the vol change of the Dec-2028 call. Rungs 4 and 6 also by quote width.
D. The power of the wander rule, the coverage of the intervals on the real days with noise that follows the quote width,
   intervals on runs of large days, the premium comparison by quote width, and the holders' difference by end date.
E. Corrected: the span from 10-19 was called "not chosen by outcome", but its end date was known. The bridge step "the
   vendor's mark" is the mark against the listed mid: both can make it. The premium is read at the close of a large day,
   not after it. The equal-exposure dollars are no longer printed, because with the other tables they give back a quote.
   The first run also printed the two parts of the whole-fall gap change (XX's vol, the listed vol). These two numbers were
   seen. The second is close to the subject of a frozen hypothesis, so they are no longer printed.
F. Inputs are now cut at CUTOFF, so a later capture or import changes nothing.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import sys
import time
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np  # noqa: E402

from definedtarget import calendar as nyse  # noqa: E402
from definedtarget import tracking as tr  # noqa: E402

AFTER = "===== AFTER THE LOOK"
PROTOCOL, LATER = (__doc__.replace("\r", "").split("\n" + AFTER)[0], AFTER + __doc__.replace("\r", "").split(AFTER)[1])
CUTOFF = "2026-12-24T23:59:59Z"                  # every input file saved by the end of that UTC day
BARS = "spy_5min_extended_2026-12-25.json"       # data/external: SPY 5-minute bars of the extended session
EARLY_CLOSE = {date(2026, 11, 27): 13}           # New York hour of the close, where it is not 16:00
LABEL = ("Exploratory. One sell-off, about 40 closes. These closes also feed frozen hypotheses. This study changes no "
         "band, convention or verdict.")
FIRST, FIRST_LISTED, LAST = date(2026, 10, 14), date(2026, 10, 19), date(2026, 12, 21)
TOP, LOW = date(2026, 10, 30), date(2026, 12, 15)
SPANS = (("fall", TOP, LOW), ("rebound (hindsight low)", LOW, LAST), ("fall and rebound", TOP, LAST),
         ("first to last listed close", FIRST_LISTED, LAST))
SKIP_LEVEL = (date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18))
CASES = (("plain S&P/SPY ratio", dict(plain_ratio=True)), ("+50 bp on both curves", dict(spread=0.005)),
         ("the 16:13 reading", dict(late=True)), ("clean days only", dict(clean_only=True)),
         ("threshold 0.75%", dict(threshold=0.75)), ("threshold 1.5%", dict(threshold=1.5)),
         ("continuous dividends", dict(continuous=True)),
         ("without 10-23 and 10-29", dict(drop=(date(2026, 10, 23), date(2026, 10, 29)))),
         ("quadratic smile", dict(quadratic=True)), ("XX valued at the next session", dict(next_session=True)),
         ("term slope for 20 days", dict(term=True)))
CAPS = (1.4, 1.0, 0.75, 0.60)
CLOCK_CASES = (("XX's mark at 16:15", dict(mark_clock=True)),
               ("both sides at their own clock time", dict(mark_clock=True, quote_clock=True)))
PREMIUM_CASES = ("clean days only", "threshold 0.75%", "threshold 1.5%", "without 10-23 and 10-29")


class Tally:
    """Formats numbers and counts them, so the output can say how many statistics it holds."""
    n = 0

    @classmethod
    def f(cls, x, spec="+.2f"):
        cls.n += 1
        return format(x, spec) if math.isfinite(x) else "n/a"


num = Tally.f


def show(iv, spec="+.2f"):
    """An Interval as text: mean +/- half-width [leave-one-out range] (days, up/down), or the mean and count only."""
    if iv.n == 0:
        return "no days"
    if iv.n < tr.MIN_EVENTS:
        return f"{num(iv.mean, spec)} ({iv.n} day{'s' if iv.n > 1 else ''}, no interval)"
    return (f"{num(iv.mean, spec)} +/- {num(iv.half, spec.replace('+', ''))} [{num(iv.loo_lo, spec)} to "
            f"{num(iv.loo_hi, spec)}] ({iv.n} days, {iv.up} up / {iv.down} down)")


# ---------------------------------------------------------------- the data

def late_prices(text, days):
    """{day: ((minutes after the close, SPY), ...)}: the opens of the 5-minute bars in the hour after each close."""
    b = json.loads(text)["bars"]
    out = {}
    for t, price in zip(b["t"], b["o"]):
        ny = datetime.fromtimestamp(t, tz=timezone.utc).astimezone(tr.listed.NEW_YORK)
        minutes = 60 * (ny.hour - EARLY_CLOSE.get(ny.date(), 16)) + ny.minute
        if ny.date() in days and 0 <= minutes <= 60:
            out.setdefault(ny.date(), []).append((minutes, float(price)))
    return {d: tuple(sorted(v)) for d, v in out.items()}


def load():
    """Everything the study reads as of CUTOFF, plus {group: files and combined SHA-256} for the manifest."""
    from definedtarget.forward import parse
    with parse.captured_by(CUTOFF):
        return _load()


def _load():
    from definedtarget import curves, marks
    from definedtarget.forward import fetch, parse, reconcile
    root = fetch.data_dir()
    hold = parse.load_holdings(root, accounts=None, all_versions=False)
    hold = hold[(hold["as_of"] >= FIRST) & (hold["as_of"] <= LAST)]
    full = parse.load_holdings(root, accounts=("XX",), all_versions=False)
    state = reconcile.fund_state(full, parse.load_fund_daily(root, "XX"))
    unexplained, _known = reconcile.failures(state[(state["as_of"] >= FIRST) & (state["as_of"] <= LAST)])
    if unexplained:
        raise ValueError(f"the issuer's files break an accounting identity: {unexplained}")
    spots, by_date, divs = marks.load_spots(root), curves.load_treasury(root), marks.load_dividends(root)
    no_clean = {x for d, _ in divs for x in (d, nyse.previous_session(d))}
    bars = root / "external" / BARS
    late = late_prices(bars.read_text(encoding="utf-8"), set(state["as_of"]))
    closes = []
    for r in state[(state["as_of"] >= FIRST) & (state["as_of"] <= LAST)].itertuples():
        if (r.strike, r.expiry) != (tr.XX_STRIKE, tr.XX_EXPIRY) or abs(100 * r.contracts_per_share - tr.OPTIONS) > 1e-9:
            raise ValueError(f"{r.as_of}: the fund no longer holds 0.48 of the option that this study compares")
        spy, spx, _src = spots[r.as_of]
        closes.append(tr.Close(r.as_of, spy, spx, curves.curve_on(by_date, r.as_of), tuple(divs), r.nav_published,
                               r.market_price, r.mark, not (r.flow_day or r.day_after_flow or r.as_of in no_clean),
                               late.get(r.as_of, ())))
    readings, refused, files = {}, 0, {"listed replies": []}
    for folder, source in (("tradingview_chain", tr.CHAIN), ("tradingview_strips", tr.STRIPS)):
        for p in sorted((root / "raw" / folder).glob("*/*.json")):
            if (not FIRST_LISTED.isoformat() <= p.parent.name <= LAST.isoformat()
                    or p.stem > CUTOFF.replace("-", "").replace(":", "")):
                continue
            files["listed replies"].append(p)
            when = datetime.strptime(p.stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            if source == tr.STRIPS:
                try:
                    day, reading = tr.read_short(p.read_text(encoding="utf-8"), when)
                    readings.setdefault(day, []).append(reading)
                except ValueError:
                    pass                                         # no Dec-2028 quote: that benchmark lacks this reading
            try:
                day, reading = tr.read_reply(p.read_text(encoding="utf-8"), when, source)
            except ValueError:
                refused += 1
                continue
            readings.setdefault(day, []).append(reading)
    deep = {}
    d = hold[hold["is_option"] & (hold["opt_underlying"] == "SPY") & (hold["opt_cp"] == "C")
             & (hold["opt_strike"] > 2) & (hold["opt_strike"] < 100)]
    for r in d.itertuples():
        deep.setdefault(r.as_of, {})[(float(r.opt_strike), r.opt_expiry)] = float(r.price)
    stamped = {}
    recs = [r for r in parse.saved_versions(root, "bidask_xx") if r["name"] == "bidask_xx.json"]
    for rec in recs:
        j = json.loads(parse.read_text(root, rec))
        stamped[datetime.fromtimestamp(j["timestamp"] / 1000, tz=timezone.utc)] = float(j["level"]) / 100.0
    spreads = {}
    for x in closes:
        after = [t for t in stamped if (t.astimezone(tr.listed.NEW_YORK).date(), t.astimezone(tr.listed.NEW_YORK).hour)
                 >= (x.day, 16)]
        spreads[x.day] = stamped[min(after)]
    path = lambda rec: fetch.data_dir(root) / rec["path"]  # noqa: E731
    newest = {r["name"]: r for r in parse.saved_versions(root, "holdings_")}
    files["holdings"] = [path(r) for name, r in newest.items()
                         if datetime.strptime(name[9:17], "%m%d%Y").date() <= LAST]
    files["fund history"] = [path(parse.saved_versions(root, "xx_daily")[-1])]
    files["reference closes"] = [path(r) for r in parse.saved_versions(root, "daily_instrument_pricing.csv")]
    files["treasury curves"] = [path(r) for r in parse.saved_versions(root, "par_yield_curve_")]
    files["spread feed"] = [path(r) for r in recs]
    files["hand-kept closes and dividends"] = [path(parse.saved_versions(root, n)[-1])
                                               for n in ("tv_closes.csv", "spy_dividends.csv")]
    files["SPY bars after the close"] = [bars]
    prints = {}
    for group, ps in files.items():                       # digests only: file names carry clock times
        h = hashlib.sha256("".join(sorted(hashlib.sha256(p.read_bytes()).hexdigest() for p in ps)).encode())
        prints[group] = {"files": len(ps), "sha256": h.hexdigest()}
    return dict(closes=closes, readings=readings, refused=refused, deep=deep, spreads=spreads, dividends=divs), prints


# ---------------------------------------------------------------- the report

def counts(w):
    f = tr.build(w["closes"], w["readings"])
    have = np.isfinite(f.g)
    picked = [tr.pick(c, w["readings"].get(c.day, ())) for c in w["closes"]]
    y = have[1:] & have[:-1]
    clean = np.array([c.clean for c in w["closes"]])[1:]
    both = [c for c in w["closes"] if timing_pair(c, w["readings"].get(c.day, ())) is not None]
    big = np.abs(f.r) >= 1.0
    gone = [i for i, d in enumerate(f.days) if d >= FIRST_LISTED and not have[i]]
    print(f"Listed closes used: {num(have.sum(), 'd')} of {num(sum(d >= FIRST_LISTED for d in f.days), 'd')} sessions "
          f"({num(sum(p is not None and p.source == tr.CHAIN for p in picked), 'd')} from the chain, "
          f"{num(sum(p is not None and p.source == tr.STRIPS for p in picked), 'd')} from the strips); replies refused: "
          f"{num(w['refused'], 'd')}; missing closes: {num(len(gone), 'd')}, of which "
          f"{num(int(big[gone].sum()), 'd')} were large days")
    print(f"One-session listed changes: {num(int(y.sum()), 'd')} ({num(int((y & clean).sum()), 'd')} on clean days); closes "
          f"with both readings: {num(len(both), 'd')}; NAV closes: {num(len(f.days), 'd')}")
    return f, big


def timing_pair(close, readings):
    """The change of the 10,000 mid vol from the chain reading to the strips reading of one close (points), or None."""
    v = {}
    for source, case in ((tr.CHAIN, tr.BASE), (tr.STRIPS, replace(tr.BASE, late=True))):
        r = tr.pick(close, readings, case)
        if r is not None and r.source == source:
            v[source] = 100.0 * tr.quote_vols(close, 10000, r.quotes[10000])[1]
    return v[tr.STRIPS] - v[tr.CHAIN] if len(v) == 2 else None


def events(f, what, side=0):
    return tuple(tr.interval(x) for x in tr.event_values(f.r, tr.daily(f, what), f.case.threshold, side))


def three_rows(f, what, unit):
    for side, name in ((0, "falls and rises together"), (-1, "falls alone"), (1, "rises alone")):
        d0, d1, d01 = events(f, what, side)
        print(f"  {name}: D0 {show(d0)}; D1 {show(d1)}; D01 {show(d01)} {unit}")


def robust(word, base_ok, cases):
    """'stands', or 'not robust' with the cases that break the signs of the word."""
    bad = [n for n, ok in cases if not ok]
    if not base_ok:
        return f"{word} (it rests on no sign)"
    return f"{word}: stands in all {len(cases)} sensitivities" if not bad else f"{word}: NOT ROBUST (broken by: {'; '.join(bad)})"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cells(d):
    """Three intervals as table cells, then the count of D0 and the word."""
    return (" | ".join(f"{num(x.mean)} +/- {num(x.half, '.2f')}" if x.n >= tr.MIN_EVENTS else show(x) for x in d)
            + f" | {' / '.join(num(x.n, 'd') for x in d)} | {tr.tracking_word(*d)} |")


def report(w, raw_dir=None):
    print(LABEL)
    print(f"Protocol of the first run, SHA-256: {digest(PROTOCOL)}; section added after the look: {digest(LATER)}")
    print("\n== Sample ==")
    f, big = counts(w)
    n = len(f.days)
    iw = np.array([d >= FIRST_LISTED for d in f.days])
    print(f"Large days: {num(int((big & (f.r < 0)).sum()), 'd')} falls and {num(int((big & (f.r > 0)).sum()), 'd')} rises in the "
          f"NAV sample; with a listed change: {num(events(f, 'gap', -1)[0].n, 'd')} falls and "
          f"{num(events(f, 'gap', 1)[0].n, 'd')} rises")
    frames = {name: tr.build(w["closes"], w["readings"], replace(tr.BASE, **kw)) for name, kw in CASES}

    print("\n== Q1. Does the mark track the listed call? ==")
    level = 100.0 * tr.OPTIONS * (f.mark - f.twin) / f.nav
    day = np.array(f.days)
    phases = (("all closes", iw), ("before the fall", iw & (day <= TOP)), ("the fall", (day > TOP) & (day <= LOW)),
              ("the rebound", day > LOW))
    print("| closes | n | gap g, points: median (10% to 90%) | NAV effect, % of NAV: median (10% to 90%) | half-spread, points: median |")
    print("|---|---|---|---|---|")
    for name, m in phases:
        k = m & np.isfinite(f.g)
        q = lambda x: f"{num(np.median(x[k]))} ({num(np.quantile(x[k], .1))} to {num(np.quantile(x[k], .9))})"  # noqa: E731,B023
        print(f"| {name} | {num(int(k.sum()), 'd')} | {q(f.g)} | {q(level)} | {num(np.median(f.h[k]), '.2f')} |")
    share, wander = tr.inside_quote(f), tr.wander(f.g)
    tracks = share >= 0.90
    alt = [(name, (tr.inside_quote(x) >= 0.90) == tracks) for name, x in frames.items()]
    print(f"Closes with |g - median g| inside the median half-spread: {num(share, '.0%')}. "
          + robust("tracks inside the quote" if tracks else "does not track inside the quote", True, alt))
    alt = [(name, (tr.wander(x.g) > 1.8) == (wander > 1.8)) for name, x in frames.items()]
    print(f"RMS gap change over 10 sessions / over 1 session: {num(wander, '.2f')} (noise 1.0, random walk 3.2; one session "
          f"{num(tr.rms(np.diff(f.g)), '.2f')} points). "
          + robust("the gap wanders" if wander > 1.8 else "the gap does not wander", True, alt))
    a, b = f.at(TOP), f.at(LOW)
    print(f"Gap change over the fall, {TOP} to {LOW} (not blind): {num(f.g[b] - f.g[a])} points, "
          f"{num(tr.nav_effect(f, a, b))}% of the starting NAV")

    print("\n== Q2. Slower or flatter? ==")
    print("Prior (F11, F12): the mark moves more than the listed call on large days.")
    print(" Gap change, points:")
    three_rows(f, "gap", "points")
    print(" The same as a NAV effect, % of NAV:")
    three_rows(f, "nav_effect", "% of NAV")
    d = events(f, "gap")
    word = tr.tracking_word(*d)
    alt = [(name, tr.signs_hold(word, [x.mean for x in events(g, "gap")])) for name, g in frames.items()]
    print(f"Word: {robust(word, word != tr.NO_WORD, alt)}. Half-width of D0: {num(d[0].half, '.2f')} points.")
    full = [name for name, g in frames.items() if tr.tracking_word(*events(g, "gap")) == word]
    print(f"The intervals alone give this word in {num(len(full), 'd')} of {num(len(frames), 'd')} sensitivities; the same rule on "
          f"the NAV effect gives: {tr.tracking_word(*events(f, 'nav_effect'))}.")
    pairs = [(timing_pair(c, w["readings"].get(c.day, ())), bool(big[i])) for i, c in enumerate(w["closes"])]
    pairs = [(v, large) for v, large in pairs if v is not None]
    t_all, t_big = tr.rms([v for v, _ in pairs]), tr.rms([v for v, large in pairs if large])
    n_big = sum(large for _, large in pairs)
    limited = t_all > 0.10 or (n_big >= tr.MIN_EVENTS and t_big > 0.10)
    print(f"Quote timing: the 10,000 vol moved {num(t_all, '.2f')} points RMS between the two readings of a close "
          f"({num(len(pairs), 'd')} closes); large days {num(t_big, '.2f')} ({num(n_big, 'd')}), other days "
          f"{num(tr.rms([v for v, large in pairs if not large]), '.2f')}. Q2 is {'limited' if limited else 'not limited'} by timing.")
    e = tr.vendor_level_error(w["closes"], w["deep"])
    e[[i for i, x in enumerate(f.days) if x in SKIP_LEVEL]] = np.nan
    ok = np.isfinite(e)
    print(f"The vendor's index level: daily change against SPY's, RMS {num(tr.rms(e[ok & big]), '.3f')}% on "
          f"{num(int((ok & big).sum()), 'd')} large days and {num(tr.rms(e[ok & ~big]), '.3f')}% on "
          f"{num(int((ok & ~big).sum()), 'd')} other days; signed by the index move on large days "
          f"{show(tr.interval(np.sign(f.r[ok & big]) * e[ok & big]), '+.3f')} % of SPY")

    print("\n== Q3. The premium (market price / NAV - 1) ==")
    prem = tr.premium(f)
    for name, m in (("at the close of large falls", big & (f.r < 0)),
                    ("at the close of large rises", big & (f.r > 0)), ("other days", ~big)):
        print(f"  {name}: mean {num(prem[m].mean())}%, median {num(np.median(prem[m]))}% ({num(int(m.sum()), 'd')} closes)")
    print(" Change of the premium, points of NAV:")
    three_rows(f, "premium", "points")
    d = events(f, "premium")
    rev = tr.reverses(*d)
    alt = []
    for name in PREMIUM_CASES:
        m = [x.mean for x in events(frames[name], "premium")]
        alt.append((name, m[0] * d[0].mean > 0 and m[1] * d[1].mean > 0))
    print("Word: " + (robust("reverses", True, alt) if rev else "no reversal this sample can show"))
    k = np.isfinite(f.g)
    med = float(np.median(f.g[k]))
    cash = f.nav - tr.OPTIONS * f.mark
    based = np.array([tr.OPTIONS * tr.reprice(f, i, f.L[i] + med) + cash[i] if k[i] else np.nan for i in range(n)])
    other = 100.0 * (f.market / based - 1.0)
    print(f"RMS premium on the {num(int(k.sum()), 'd')} listed closes: over NAV {num(tr.rms(prem[k]), '.2f')}%, over a "
          f"listed-based NAV {num(tr.rms(other[k]), '.2f')}%")
    half = np.array([w["spreads"][x] for x in f.days]) * 50.0
    print(f"Half of the issuer's 30-day median spread: {num(half[0], '.2f')}% at the start, median {num(np.median(half), '.2f')}%, "
          f"{num(half[-1], '.2f')}% at the end")

    print("\n== Q4. Does the model predict NAV on large days? ==")
    err = tr.ladder_errors(f)
    listed = np.isfinite(err[6])
    for title, base, rungs in ((f"All {n - 1} NAV changes", np.isfinite(err[4]), (1, 2, 3, 4, 5, 7)),
                               (f"The {int(listed.sum())} listed changes", listed, (1, 2, 3, 4, 5, 6))):
        print(f" {title}; actual minus predicted NAV return, % of NAV, mean / RMSE:")
        sets = (("all", base), ("large days", base & big), ("large falls", base & big & (f.r < 0)),
                ("large rises", base & big & (f.r > 0)))
        print("| prediction | " + " | ".join(f"{s} ({int(m.sum())})" for s, m in sets) + " |\n|---|" + "---|" * len(sets))
        for k in rungs:
            print(f"| {k}. {tr.RUNGS[k]} | " + " | ".join(
                f"{num(err[k][m].mean())} / {num(tr.rms(err[k][m]), '.2f')}" for _, m in sets) + " |")
    m = listed & big
    better, always = tr.helps(err[6][m], err[4][m])
    alt = []
    for name, g in frames.items():
        e2 = tr.ladder_errors(g)
        mm = np.isfinite(e2[6]) & (np.abs(g.r) >= g.case.threshold) & (g.clean | (not g.case.clean_only))
        alt.append((name, tr.helps(e2[6][mm], e2[4][mm])[0]))
    turned = [name for name, lower in alt if lower != better]
    print(f"Rung 6 against rung 4 on the {int(m.sum())} large listed days: RMSE {num(tr.rms(err[6][m]), '.2f')} against "
          f"{num(tr.rms(err[4][m]), '.2f')}; lower in the base: {better}; in every leave-one-day-out sample: {always}. "
          + (robust("the listed vol helps", True, alt) if better and always else "The listed vol does not clearly help.")
          + f" Cases that turn the ranking round: {'; '.join(turned) or 'none'}.")
    p = tr.predict(f, a, b)
    print(f"The whole fall as one span: actual {num(100 * (f.nav[b] / f.nav[a] - 1), '+.1f')}%; predicted "
          + ", ".join(f"rung {k} {num(p[k], '+.1f')}%" for k in (1, 2, 4, 6)))

    print("\n== Q5. What did each holder get? ($1 becomes) ==")
    cols = {name: tr.multiples(f, f.at(x), f.at(y), w["spreads"][x], w["spreads"][y], w["dividends"])
            for name, x, y in SPANS}
    print("| holder | " + " | ".join(f"{name}: {x} to {y}" for name, x, y in SPANS) + " |\n|---|" + "---|" * len(SPANS))
    for holder in cols[SPANS[0][0]]:
        print(f"| {holder} | " + " | ".join(num(cols[name][holder], ".3f") for name, _, _ in SPANS) + " |")
    print(" The bridge, log points x 100 (the steps add up):")
    br = {name: tr.bridge(f, f.at(x), f.at(y), w["spreads"][x], w["spreads"][y]) for name, x, y in SPANS}
    print("| step | " + " | ".join(name for name, _, _ in SPANS) + " |\n|---|" + "---|" * len(SPANS))
    for j, (step, _v) in enumerate(br[SPANS[0][0]][0]):
        print(f"| {step} | " + " | ".join(num(100 * br[name][0][j][1], "+.1f") for name, _, _ in SPANS) + " |")
    print("| total: XX after half the spread each way | " + " | ".join(num(100 * br[name][1], "+.1f") for name, _, _ in SPANS)
          + " |")
    for lag in (5, 10, 20):
        d = tr.span_differences(f, lag)
        print(f"  XX at NAV minus the listed call at mid, over {lag} sessions: min {num(d.min(), '+.1f')}, median "
              f"{num(np.median(d), '+.1f')}, max {num(d.max(), '+.1f')} points ({num(d.size, 'd')} overlapping spans)")
    print(f"  Equal exposure: one listed contract is {num(tr.shares_per_contract(f.rho[f.at(TOP)]), ',.0f')} XX shares on {TOP}")

    print("\n== Sensitivities (gap in points; one change at a time) ==")
    print("| case | median g | inside the quote | 10-session / 1-session RMS | D0 | D1 | D01 | days | word | RMSE rung 4 / rung 6, large listed days |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for name, g in {"base": f, **frames}.items():
        d = events(g, "gap")
        e2 = tr.ladder_errors(g)
        mm = np.isfinite(e2[6]) & (np.abs(g.r) >= g.case.threshold) & (g.clean | (not g.case.clean_only))
        print(f"| {name} | {num(np.nanmedian(g.g))} | {num(tr.inside_quote(g), '.0%')} | {num(tr.wander(g.g), '.2f')} | "
              + " | ".join(f"{num(x.mean)} +/- {num(x.half, '.2f')}" for x in d)
              + f" | {num(d[0].n, 'd')} | {tr.tracking_word(*d)} | {num(tr.rms(e2[4][mm]), '.2f')} / {num(tr.rms(e2[6][mm]), '.2f')} |")
    print("| premium case | D0 | D1 | D01 | days |\n|---|---|---|---|---|")
    for name in PREMIUM_CASES:
        d = events(frames[name], "premium")
        print(f"| {name} | " + " | ".join(f"{num(x.mean)} +/- {num(x.half, '.2f')}" for x in d) + f" | {num(d[0].n, 'd')} |")
    after_the_look(w, f, big, err)
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        buf = io.StringIO()
        out = csv.writer(buf, lineterminator="\n")
        keys = [k for k in f.col if k not in ("clean",)]
        out.writerow(["day", *keys, "dg", "nav_effect", "premium", *(f"err{k}" for k in err)])
        extra = [tr.daily(f, "gap"), tr.daily(f, "nav_effect"), prem, *err.values()]
        for i in range(n):
            out.writerow([f.days[i], *(f.col[k][i] for k in keys), *(x[i] for x in extra)])
        (raw_dir / "xx_vs_listed_daily.csv").write_text(buf.getvalue(), encoding="utf-8")
    print(f"\nStatistics printed above: {Tally.n}. The five headlines are named in the protocol; every other number is secondary.")
    return f


def after_the_look(w, f, big, err):
    """The checks of the section AFTER THE LOOK in the module docstring, in the order A to D."""
    print("\n== After the look A. The width of the listed quote, and a second benchmark ==")
    print("Chosen with the results known. These numbers can weaken a word of the protocol, not make one.")
    k = np.isfinite(f.g)
    rel = 100.0 * (f.ask - f.bid) / (0.5 * (f.ask + f.bid))
    q = lambda x, *p: [num(v, ".2f") for v in (np.quantile(x, p))]  # noqa: E731
    print("Half-spread of the Dec-2029 10,000 call, points: median {}, 90th percentile {}, maximum {}".format(*q(f.h[k], .5, .9, 1)))
    print(f"Quoted spread, % of the mid: median {num(np.median(rel[k]), '.0f')}, 90th percentile "
          f"{num(np.quantile(rel[k], .9), '.0f')}, maximum {num(rel[k].max(), '.0f')}")
    s = np.isfinite(f.S)
    print("Dec-2028 10,000 call: {} closes; half-spread, points: median {}, 90th percentile {}, maximum {}".format(
        num(int(s.sum()), "d"), *q(f.S_h[s], .5, .9, 1)))
    print(f"RMS one-session change of the gap: to the Dec-2029 call {num(tr.rms(np.diff(f.g)), '.2f')}, to the Dec-2028 call "
          f"{num(tr.rms(np.diff(f.g28)), '.2f')} points")
    dg, d28 = tr.daily(f, "gap"), tr.daily(f, "gap28")
    wide = np.concatenate([[np.nan], np.maximum(f.h[1:], f.h[:-1])])
    m = big & np.isfinite(dg)
    cut = float(np.median(wide[m]))
    both = np.isfinite(dg) & np.isfinite(d28)
    of = lambda fr, y: tuple(tr.interval(x) for x in tr.event_values(fr.r, y))  # noqa: E731
    print("| gap change on large days, points | D0 | D1 | D01 | days | word |\n|---|---|---|---|---|---|")
    print("| the protocol's base case | " + cells(of(f, dg)))
    for cap in CAPS:
        g = tr.build(w["closes"], w["readings"], replace(tr.BASE, max_half=cap))
        print(f"| closes with a half-spread up to {cap:.2f} ({num(int(np.isfinite(g.g).sum()), 'd')}) | " + cells(of(g, tr.daily(g, "gap"))))
    print("| against the Dec-2028 call | " + cells(of(f, d28)))
    print("| against the Dec-2029 call, changes that have both | " + cells(of(f, np.where(both, dg, np.nan))))
    print("| against the Dec-2028 call, changes that have both | " + cells(of(f, np.where(both, d28, np.nan))))
    for name, sel in (("tighter", wide <= cut), ("wider", wide > cut)):
        x = np.sign(f.r[m & sel]) * dg[m & sel]
        print(f"D0 on the {name} half of the large-day changes (split at {num(cut, '.2f')} points): {show(tr.interval(x))} points")
    print("With one cluster per run of large days: " + "; ".join(
        f"{lab} {num(a)} +/- {num(h, '.2f')} ({num(c, 'd')} runs)" for lab, (a, h, c) in zip(("D0", "D1", "D01"), tr.run_interval(f.r, dg))))
    for name, x, y in SPANS:
        i, j = f.at(x), f.at(y)
        print(f"  Gap change, {name}: to the Dec-2029 call {num(f.g[j] - f.g[i])}, to the Dec-2028 call {num(f.g28[j] - f.g28[i])} points")

    print("\n== After the look B. The clock ==")
    closes = w["closes"]
    times = (("the official close", None), *((f"16:{x:02d}", x) for x in (5, 10, 15, 20, 30)))
    levels = {}
    for name, x in times:
        spots = [c.spy if x is None else tr.spy_after(c, x) for c in closes]
        levels[name] = tr.vendor_level_error(closes, w["deep"], spots)
    ok = np.all([np.isfinite(e) for e in levels.values()], axis=0) & ~np.isin(np.array(f.days), SKIP_LEVEL)
    print(f"SPY level inside the vendor's deep calls, daily change less SPY's change at a clock time, RMS % ({num(int(ok.sum()), 'd')} "
          f"changes; {num(int((ok & big).sum()), 'd')} large days): "
          + "; ".join(f"{name} {num(tr.rms(e[ok]), '.3f')} ({num(tr.rms(e[ok & big]), '.3f')})" for name, e in levels.items()))
    clocks = {name: tr.build(closes, w["readings"], replace(tr.BASE, **kw)) for name, kw in CLOCK_CASES}
    c15, c2 = clocks.values()
    t = np.isfinite(c15.X)
    print(f"XX's vol at 16:15 less its vol at the close: RMS {num(tr.rms(c15.X - f.X), '.2f')}, largest "
          f"{num(np.nanmax(np.abs(c15.X - f.X)), '.2f')} points ({num(int(t.sum()), 'd')} closes)")
    print("| gap change on large days, points; the same changes in every row | D0 | D1 | D01 | days | word |\n|---|---|---|---|---|---|")
    same = np.isfinite(tr.daily(c2, "gap"))
    for name, fr in (("the protocol's base case", f), *clocks.items()):
        print(f"| {name} | " + cells(of(fr, np.where(same, tr.daily(fr, "gap"), np.nan))))
    same = np.isfinite(tr.daily(c2, "gap28"))
    for name, fr in (("the protocol's base case", f), *clocks.items()):
        print(f"| Dec-2028 call: {name} | " + cells(of(fr, np.where(same, tr.daily(fr, "gap28"), np.nan))))
    e15 = tr.ladder_errors(c15)
    p = np.isfinite(e15[4])
    print(f"Full repricing at the old vol, RMSE % of NAV, SPY at the close / at 16:15: all {num(int(p.sum()), 'd')} changes "
          f"{num(tr.rms(err[4][p]), '.2f')} / {num(tr.rms(e15[4][p]), '.2f')}; {num(int((p & big).sum()), 'd')} large days "
          f"{num(tr.rms(err[4][p & big]), '.2f')} / {num(tr.rms(e15[4][p & big]), '.2f')}")
    prem, back = tr.premium(f), 100.0 * (f.market / tr.nav_at_close(f, c15) - 1.0)
    print(f"RMS premium, NAV as published / moved back to the close: {num(tr.rms(prem[t]), '.2f')}% / {num(tr.rms(back[t]), '.2f')}%; "
          f"the move alone {num(tr.rms(back[t] - prem[t]), '.2f')}%, largest {num(np.max(np.abs(back[t] - prem[t])), '.1f')}%")
    for name, m2 in (("at the close of large falls", big & (f.r < 0)), ("at the close of large rises", big & (f.r > 0)), ("other days", ~big)):
        print(f"  mean premium {name} ({num(int((m2 & t).sum()), 'd')}): {num(prem[m2 & t].mean())}% / {num(back[m2 & t].mean())}%")
    change = np.concatenate([[np.nan], np.diff(back)])
    for name, y in (("as published", np.where(np.isfinite(change), tr.daily(f, "premium"), np.nan)), ("moved back", change)):
        print(f"  change of the premium on large days, NAV {name}: " + "; ".join(
            f"{lab} {show(x)}" for lab, x in zip(("D0", "D1", "D01"), of(f, y))))

    print("\n== After the look C. Does a listed vol help the prediction of NAV? (RMSE, % of NAV, large days) ==")
    m = big & np.isfinite(err[6])
    for name, sel in (("tighter", wide <= cut), ("wider", wide > cut)):
        x = m & sel
        print(f"  The {name} half of the Dec-2029 changes ({num(int(x.sum()), 'd')}): old vol {num(tr.rms(err[4][x]), '.2f')}, with the "
              f"Dec-2029 change {num(tr.rms(err[6][x]), '.2f')}")
    x = big & np.isfinite(err[8])
    lower, always = tr.helps(err[8][x], err[4][x])
    print(f"  Days with a Dec-2028 change ({num(int(x.sum()), 'd')}): old vol {num(tr.rms(err[4][x]), '.2f')}, with the Dec-2028 change "
          f"{num(tr.rms(err[8][x]), '.2f')}; lower: {lower}; in every leave-one-day-out sample: {always}")
    x &= np.isfinite(err[6])
    print(f"  Days with both ({num(int(x.sum()), 'd')}): old vol {num(tr.rms(err[4][x]), '.2f')}, with the Dec-2029 change "
          f"{num(tr.rms(err[6][x]), '.2f')}, with the Dec-2028 change {num(tr.rms(err[8][x]), '.2f')}")

    print("\n== After the look D. What the rules of this study can and cannot see ==")
    listed = np.array(f.days) >= FIRST_LISTED
    one = tr.rms(np.diff(f.g))
    print("Share of 20,000 made-up samples where the wander rule finds a true gap that walks this many points a day: "
          + ", ".join(f"{x:.2f}: {num(tr.wander_power(k[listed], x, one), '.0%')}" for x in (.05, .08, .10, .12, .15)))
    got = [tr.coverage(f.r, f.h, c) for c in (.15, .25, .35)]
    lo, hi = np.min([g for g, _ in got], axis=0), np.max([g for g, _ in got], axis=0)
    print("Coverage of the 90% intervals on the real days, with noise that follows the quote width: "
          + ", ".join(f"{lab} {num(a, '.1%')} to {num(b, '.1%')}" for lab, a, b in zip(("D0", "D1", "D01"), lo, hi))
          + f"; false words {num(min(x for _, x in got), '.1%')} to {num(max(x for _, x in got), '.1%')}")
    med = float(np.median(f.g[k]))
    based = np.array([tr.OPTIONS * (tr.reprice(f, i, f.L[i] + med) - f.mark[i]) + f.nav[i] if k[i] else np.nan for i in range(len(k))])
    other = 100.0 * (f.market / based - 1.0)
    for name, sel in (("tighter", f.h <= np.nanmedian(f.h)), ("wider", f.h > np.nanmedian(f.h))):
        print(f"  RMS premium on the {num(int((k & sel).sum()), 'd')} closes with {name} quotes: over NAV {num(tr.rms(prem[k & sel]), '.2f')}%, "
              f"over the listed-based NAV {num(tr.rms(other[k & sel]), '.2f')}%")
    d = tr.end_dates(f, FIRST_LISTED)
    print(f"  XX at NAV minus the listed call at mid from {FIRST_LISTED}, over all end dates 5 sessions or more later: min "
          f"{num(d.min(), '+.1f')}, median {num(np.median(d), '+.1f')}, max {num(d.max(), '+.1f')}, last {num(d[-1], '+.1f')} points "
          f"({num(d.size, 'd')} end dates)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--counts", action="store_true", help="print the sample sizes only")
    args = ap.parse_args()
    t0 = time.perf_counter()
    world, prints = load()
    if args.counts:
        counts(world)
        sys.exit(0)
    from definedtarget.montecarlo import manifest
    with manifest.run("xx_vs_listed_study", sys.argv[1:], REPO / "results" / "manifests", REPO,
                      ("scripts/xx_vs_listed_study.py", "definedtarget/tracking.py"),
                      settings={"protocol_sha256": digest(PROTOCOL), "after_the_look_sha256": digest(LATER), "cutoff": CUTOFF,
                                "inputs": prints}) as run:
        report(world, REPO / "results" / "raw")
    print(f"\nrun time {time.perf_counter() - t0:.1f} s; run manifest: results/manifests/{run['path'].name}")
