"""The monthly forecast check (definedtarget/forward/forecast.py, protocol FC1) on made-up inputs (no data needed).

Judges: the calendar of origins and targets (rule 1); the short time grid gives the same numbers as the full one to
expiry; an exact answer for every model: XX's NAV at the target depends only on SPY's level there, so the share of
the forecast below a growth g equals the lognormal probability that SPY ends below the level whose NAV gives g;
the SPY PIT's closed form; fingerprints; the log's chain, refusals and deadlines; the summary; which saved index file a
forecast may read (FC2 rule 3); whether a late run sees that a table holds a file saved after the deadline; and what the forecast command does when an input or a model fails (FC2 rule 2).
"""
import json
import math
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np
from scipy.special import ndtr

from _harness import check, raises

from definedtarget import calendar as nyse, ledger, pricing, sim
from definedtarget.forward import forecast as fc

# ------------------------------------------------------------------ rule 1: origins, targets, seeds, deadlines
o = fc.origins()
check("39 origins, 2026-10-30 to 2029-12-31", len(o) == 39 and o[0][0] == date(2026, 10, 30)
      and o[-1][0] == date(2029, 12, 31))
check("first target 2026-11-30; last target is expiry 2030-01-10", o[0][1] == date(2026, 11, 30)
      and o[-1][1] == date(2030, 1, 10))
check("every origin and target is the last NYSE session of its month (or expiry)",
      all(nyse.is_session(t) and nyse.next_session(t).month != t.month for t, _ in o)
      and all(nyse.is_session(T) for _, T in o)
      and all(T == fc.EXPIRY or nyse.next_session(T).month != T.month for _, T in o))
check("each target is the next origin (months chain without gaps)", all(o[i][1] == o[i + 1][0] for i in range(38)))
raises("a close that is not an origin is refused", lambda: fc.target_for(date(2026, 10, 29)), "not an FC1 origin")
check("seed = year x 100 + month", fc.seed_for(date(2026, 10, 30)) == 202610)
check("deadline: two sessions after Fri 2026-10-30 is Tue 2026-11-03", fc.deadline(date(2026, 10, 30)) == date(2026, 11, 3))
check("on time until the END OF THE SESSION on the deadline day (rule 7; 16:00 New York = 21:00 UTC in November)",
      not fc.is_late(date(2026, 10, 30), datetime(2026, 11, 3, 20, 59, tzinfo=timezone.utc))
      and fc.is_late(date(2026, 10, 30), datetime(2026, 11, 3, 21, 1, tzinfo=timezone.utc)))
check("early closes (13:00): the day after Thanksgiving and Christmas Eve 2026; July 3 2026 is a holiday, not one",
      fc.is_early_close(date(2026, 11, 27)) and fc.is_early_close(date(2026, 12, 24))
      and not fc.is_early_close(date(2026, 7, 3)) and not fc.is_early_close(date(2026, 11, 30))
      and fc.close_time(date(2026, 11, 27)).hour == 13 and fc.close_time(date(2026, 11, 30)).hour == 16)
early = sorted({fc.deadline(c) for t, T in o for c in (t, T) if fc.is_early_close(fc.deadline(c))})
check("one FC1 deadline is an early close: 2029-07-03 (the day before Independence Day) ends at 13:00 New York",
      early == [date(2029, 7, 3)] and fc.close_time(date(2029, 7, 3)).hour == 13
      and fc.is_late(date(2029, 6, 29), datetime(2029, 7, 3, 17, 1, tzinfo=timezone.utc))
      and not fc.is_late(date(2029, 6, 29), datetime(2029, 7, 3, 16, 59, tzinfo=timezone.utc)), early)

# ------------------------------------------------------------------ made-up inputs (the README's 2026-10-13 example)
INP = fc.Inputs(date(2026, 10, 30), 778.01, 0.166, 0.0486498, 882.2603, 3.2, 995.01, 0.48, 0.2474, 22.0)
T1 = date(2026, 11, 30)
N = 200_000

for name in ("M1", "M4"):
    a = fc.simulate_growth(INP, T1, name, N)
    b = fc.simulate_growth(INP, T1, name, N, full=True)
    check(f"{name}: the short grid gives the full calendar's numbers bit for bit", np.array_equal(a[0], b[0]) and a[1:] == b[1:])

check("M4's path vol is VIX / 100, the others the mark's implied vol",
      fc.model_vols(INP)["M4"][0] == 0.22 and all(fc.model_vols(INP)[m][0] == 0.166 for m in ("M1", "M2", "M3")))

record = fc.make_forecast(INP, T1, N)


def nav_at(S, name, tau1):
    """XX's model NAV at the target with SPY at S (the closed form the simulator reprices with)."""
    _pv, iv, slide = fc.model_vols(INP)[name]
    horizon = (fc.EXPIRY - INP.origin).days / 365.0
    q = INP.rate - math.log(INP.forward / INP.spot) / INP.tau
    m = sim.Market(INP.rate, q, horizon)
    fund = sim.Fund((sim.Leg("call", 1, INP.strike, INP.options_per_share),), cash=INP.cash_per_share, fee=fc.FEE)
    return sim.share_value(fund, S, tau1, sim.vol_at(iv, 0.0, slide, S, INP.spot), m), \
        sim.share_value(fund, INP.spot, 0.0, max(iv, sim.VOL_FLOOR), m)


worst = 0.0
# The exact lognormal answer, built here from the inputs with scipy's normal CDF (independent of forecast.spy_pit):
# ln(S_T / S_t) ~ N((r - q - vol^2 / 2) tau1, vol^2 tau1), tau1 = ACT/365 years from the origin to the target.
Q = INP.rate - math.log(INP.forward / INP.spot) / INP.tau
TAU1 = (T1 - INP.origin).days / 365.0
for name, m in record["models"].items():
    vol = INP.vix / 100.0 if name == "M4" else INP.implied_vol
    check(f"{name}: the saved SPY terms are the inputs' drift, path vol and years",
          abs(m["spy_mu"] - (INP.rate - Q)) < 1e-15 and m["spy_vol"] == vol and abs(m["years"] - TAU1) < 1e-15)
    for g in (0.8, 0.95, 1.0, 1.05, 1.25):
        lo, hi = INP.spot * 0.5, INP.spot * 1.5             # solve NAV(S*) / NAV(t) = g by bisection
        n0 = nav_at(INP.spot, name, TAU1)[1]
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if nav_at(mid, name, TAU1)[0] / n0 < g else (lo, mid)
        s_star = 0.5 * (lo + hi)
        exact = float(ndtr((math.log(s_star / INP.spot) - (INP.rate - Q - 0.5 * vol * vol) * TAU1) / (vol * math.sqrt(TAU1))))
        worst = max(worst, abs(fc.pit_from_levels(m["growth_levels"], g) - exact))
        if g == 1.05:
            check(f"{name}: forecast.spy_pit equals the independent formula", abs(fc.spy_pit(m, INP.spot, s_star) - exact) < 1e-12)
check(f"every model's forecast matches the exact answer at 5 growth levels (worst gap {worst:.4f}, allowance 0.004 "
      "= 4 SE at 200,000 paths + interpolation)", worst < 0.004)

check("SPY PIT is 0.5 at SPY's lognormal median", all(abs(fc.spy_pit(m, 100.0, 100.0 * math.exp(
    (m["spy_mu"] - 0.5 * m["spy_vol"] ** 2) * m["years"])) - 0.5) < 1e-12 for m in record["models"].values()))
check("PIT strictly outside the saved points is 0.0005 / 0.9995",
      fc.pit_from_levels([1.0, 2.0], 0.5) == 0.0005 and fc.pit_from_levels([1.0, 2.0], 3.0) == 0.9995)
lv = list(np.linspace(1.0, 2.0, 999))
check("PIT exactly at the first / last saved point interpolates (0.001 / 0.999), as rule 6 says",
      fc.pit_from_levels(lv, 1.0) == 0.001 and abs(fc.pit_from_levels(lv, 2.0) - 0.999) < 1e-15)
check("the saved forecast records the library versions and the SPY close's source",
      set(record["versions"]) == {"python", "numpy", "numba", "system"} and "spot_source" in record["inputs"])
check("the record round-trips through its canonical bytes with the same fingerprint",
      fc.fingerprint(json.loads(fc.canonical(record))) == fc.fingerprint(record))
check("999 saved points per model, increasing", all(len(m["growth_levels"]) == 999 and
      np.all(np.diff(m["growth_levels"]) >= 0) for m in record["models"].values()))

# ------------------------------------------------------------------ the log
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "log.jsonl"
    on_time = datetime(2026, 11, 2, 15, 0, tzinfo=timezone.utc)
    e = fc.append_log(fc.forecast_entry(record, code={"x": "0"}), log, now=on_time)
    check("forecast entry recorded on time, chain intact", e["late"] is False and ledger.verify(log) == (True, "chain intact"))
    check("the log keeps the date, never the clock time", e["recorded_utc_date"] == "2026-11-02"
          and "recorded_utc" not in e and "15:00" not in log.read_text(encoding="utf-8"))
    raises("the same forecast twice is refused", lambda: fc.append_log(fc.forecast_entry(record, code={}), log),
           "already in the log")
    other = dict(record, origin="2026-11-30", target="2026-12-31")
    raises("an outcome without its forecast is refused", lambda: fc.append_log(fc.outcome_entry(other, {}), log),
           "no forecast")
    bad = dict(record, origin="2026-10-29")
    raises("a non-origin is refused", lambda: fc.append_log(fc.forecast_entry(bad, code={}), log), "not an FC1 origin")
    raises("dry runs never write to the public log",
           lambda: fc.append_log(fc.forecast_entry(bad, code={}), fc.LOG_PATH, any_close=True), "never write")
    pits = fc.score(record, 26.0, 27.0, 778.01, 790.0)
    late = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
    e2 = fc.append_log(fc.outcome_entry(record, pits), log, now=late)
    check("an outcome after its deadline is still recorded, marked late", e2["late"] is True and e2["pit"] == pits)
    check("log chain intact after two entries", ledger.verify(log) == (True, "chain intact"))
    raw = log.read_text(encoding="utf-8").replace('"late": false', '"late": true')
    log.write_text(raw, encoding="utf-8", newline="")
    check("an edited entry breaks the chain", ledger.verify(log)[0] is False)
    check("the log file is pure LF", b"\r\n" not in log.read_bytes())
    empty = Path(tmp) / "empty.jsonl"
    check("due: nothing before the first origin's close has passed", fc.due(date(2026, 10, 30), empty) == [])
    check("due: the first forecast is due (not late) on 2026-11-03",
          fc.due(date(2026, 11, 3), empty) == [("forecast", date(2026, 10, 30), date(2026, 10, 30), date(2026, 11, 3), False)])
    check("due: and late on 2026-11-04", fc.due(date(2026, 11, 4), empty)[0][4] is True)

entries = [{"kind": "outcome", "pit": {"M1": {"xx": p, "spy": 0.5}}} for p in (0.1, 0.3, 0.5, 0.7, 0.97)] + \
          [{"kind": "outcome", "void": "split"}]
s = fc.summary(entries)
r = s[("M1", "xx")]
check("summary: n 5 (the void skipped), mean 0.514, 3 of 5 inside 25-75%, 4 of 5 inside 5-95%",
      r["n"] == 5 and abs(r["mean"] - 0.514) < 1e-12 and r["in50"][0] == 0.6 and r["in90"][0] == 0.8
      and sum(r["histogram"]) == 5)
check("the Wilson interval brackets the share", r["in50"][1] < 0.6 < r["in50"][2])

# ------------------------------------------------------------------ fixes from the external audit of v0.3.0
nan = float("nan")
# D01: a missing or invalid number is refused, never scored or written
for label, args in (("a blank (NaN) target NAV", (26.0, nan, 778.01, 790.0)), ("a zero NAV", (26.0, 0.0, 778.01, 790.0)),
                    ("a negative SPY close", (26.0, 27.0, 778.01, -1.0))):
    raises(f"scoring refuses {label}", lambda a=args: fc.score(record, *a), "missing or invalid")
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "log.jsonl"
    fc.append_log(fc.forecast_entry(record, code={}), log, now=datetime(2026, 11, 2, 15, tzinfo=timezone.utc))
    raises("the log refuses to write a NaN (allow_nan=False)", lambda: fc.append_log(
        fc.outcome_entry(record, {"M1": {"xx": nan, "spy": 0.5}}), log,
        now=datetime(2026, 12, 2, 15, tzinfo=timezone.utc)), "json compliant")
    check("... and nothing was written, so the month can still be recorded", len(fc.read_log(log)) == 1)
    # D03: no entry before its session has ended
    raises("a forecast entry before the origin's session ends is refused (2026-10-30 15:00 New York)", lambda:
           fc.append_log(fc.forecast_entry(dict(record, origin="2026-10-30"), code={}), Path(tmp) / "x.jsonl",
                         now=datetime(2026, 10, 30, 19, tzinfo=timezone.utc)), "has not ended")
    # D19: a report after every 12 outcome entries, once, holding PITs and summaries only
    rlog = Path(tmp) / "r.jsonl"
    for t_, T_ in fc.origins()[:12]:
        rec_ = dict(record, origin=t_.isoformat(), target=T_.isoformat())
        fc.append_log(fc.forecast_entry(rec_, code={}), rlog, now=datetime(2030, 2, 1, tzinfo=timezone.utc))
        fc.append_log(fc.outcome_entry(rec_, {m: {"xx": 0.5, "spy": 0.5} for m in fc.MODELS}), rlog,
                      now=datetime(2030, 2, 1, tzinfo=timezone.utc))
    check("due lists rule 9's report after 12 outcome entries", ("report", 12, None, None, False) in fc.due(date(2030, 2, 1), rlog))
    rep = fc.append_log(fc.report_entry(fc.read_log(rlog)), rlog, now=datetime(2030, 2, 1, tzinfo=timezone.utc))
    check("the report entry holds the summary of all 12, and no NAV or return", rep["outcomes"] == 12
          and rep["summary"]["M1/xx"]["n"] == 12 and "nav" not in json.dumps(rep).lower())
    check("... and then no report is due", not any(k == "report" for k, *_ in fc.due(date(2030, 2, 1), rlog)))
    raises("the same report twice is refused", lambda: fc.append_log(fc.report_entry(fc.read_log(rlog)), rlog), "once")

# D01, D02, D04 through the command itself, on a made-up data folder
import importlib.util  # noqa: E402
import os  # noqa: E402

spec = importlib.util.spec_from_file_location("forecast_check_cli", Path(fc.REPO) / "scripts" / "forecast_check.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def data_folder(root, nav_T="27", split=False):
    (root / "tables").mkdir(parents=True, exist_ok=True)
    tau = (fc.EXPIRY - date(2026, 10, 30)).days / 365
    (root / "tables" / "xx_model_daily.csv").write_text(
        "as_of,spot,iv_disc_0bp,zero_rate_T,forward,tau,options_per_share\n"
        f"2026-10-30,778.01,0.166,0.0486,882.0,{tau},0.48\n2026-11-30,790.0,0.166,0.0486,890.0,3.1,0.48\n",
        encoding="utf-8")
    later = "2026-11-30,995.01,2030-01-10,0.4948,{},0.0096,50000\n" if split else "2026-11-30,995.01,2030-01-10,0.2474,{},0.0048,100000\n"
    (root / "tables" / "xx_state.csv").write_text(
        "as_of,strike,expiry,cash_per_share,nav_published,contracts_per_share,shares_outstanding\n"
        "2026-10-30,995.01,2030-01-10,0.2474,26,0.0048,100000\n" + later.format(nav_T), encoding="utf-8")


def args(**kw):
    from types import SimpleNamespace
    return SimpleNamespace(**{"origin": "2026-10-30", "void": None, "no_events": False, "dry_run": True,
                              "target": None, "paths": fc.PATHS, "fc2_draft": None, "late_vix": False, "late_tables": False,
                              "now": datetime(2026, 12, 2, 15, tzinfo=timezone.utc), **kw})


old_env = os.environ.get("DEFINEDTARGET_DATA")
def q(fn, *a):
    """Run a command without its printout, so only the checks print."""
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


try:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rec0 = dict(record, origin="2026-10-30", target="2026-11-30")
        for case, nav_T, split in (("blank", "", False), ("split", "54", True), ("normal", "27", False)):
            root = tmp / case
            data_folder(root / "data", nav_T, split)
            os.environ["DEFINEDTARGET_DATA"] = str(root / "data")
            store = root / "store"
            store.mkdir()
            (store / "FC1_2026-10-30.json").write_bytes(fc.canonical(rec0))
            log = root / "log.jsonl"
            fc.append_log(fc.forecast_entry(rec0, code={}), log, now=datetime(2026, 11, 2, 15, tzinfo=timezone.utc))
            if True:
                if case == "blank":
                    raises("D01: the command refuses a blank target NAV (nothing recorded)",
                           lambda: q(cli.cmd_outcome, args(no_events=True), log, store), "missing or invalid")
                    check("... and the month can still be recorded later", len(fc.read_log(log)) == 1)
                elif case == "split":
                    check("D02: a reverse split between the closes blocks scoring, even with --no-events",
                          q(cli.cmd_outcome, args(no_events=True), log, store) == 2 and len(fc.read_log(log)) == 1)
                    check("... and found the event in the data", any("reverse split" in e for _, e in
                                                                    fc.events_between(date(2026, 10, 30), date(2026, 11, 30))[0]))
                    rc = q(cli.cmd_outcome, args(void="1-for-2 reverse split (made-up notice)"), log, store)
                    last = fc.read_log(log)[-1]
                    check("... and --void records the void with its reason and no PIT", rc == 0 and "void" in last
                          and "pit" not in last)
                else:
                    check("D02: without --no-events (the operator's review) nothing is scored",
                          q(cli.cmd_outcome, args(), log, store) == 2 and len(fc.read_log(log)) == 1)
                    rc = q(cli.cmd_outcome, args(no_events=True), log, store)
                    last = fc.read_log(log)[-1]
                    check("... with it, the PITs are recorded with the review", rc == 0 and "pit" in last
                          and "operator confirmed" in last["events_review"])
        # D04: a saved forecast whose log write failed is logged on the next run, from its saved bytes
        root = tmp / "orphan"
        data_folder(root / "data")
        os.environ["DEFINEDTARGET_DATA"] = str(root / "data")
        store, log = root / "store", root / "log.jsonl"
        store.mkdir()
        (store / "FC1_2026-10-30.json").write_bytes(fc.canonical(rec0))
        rc = q(cli.cmd_forecast, args(), log, store)
        rc2 = q(cli.cmd_forecast, args(), log, store)
        check("D04: an orphaned saved forecast is logged once from its saved bytes, then refused",
              rc == 0 and rc2 == 2 and fc.read_log(log)[0]["forecast_sha256"] == fc.fingerprint(rec0))

        # Re-check of v0.3.0.1: guards that must not block an ordinary month, and voids that must not slip through
        def state(root, rows):
            (root / "tables").mkdir(parents=True, exist_ok=True)
            (root / "tables" / "xx_state.csv").write_text(
                "as_of,strike,expiry,cash_per_share,nav_published,contracts_per_share,shares_outstanding\n" +
                "".join(f"{d},{k},2030-01-10,0.2474,26,{c},100000\n" for d, k, c in rows), encoding="utf-8")
            os.environ["DEFINEDTARGET_DATA"] = str(root)

        state(tmp / "glitch", [("2026-10-30", 995.01, 0.0048), ("2026-11-10", 995.01, 0.0096),
                               ("2026-11-11", 995.01, 0.0048), ("2026-11-30", 995.01, 0.0048)])
        ev, notes = fc.events_between(date(2026, 10, 30), date(2026, 11, 30))
        check("a one-session doubling that moves back (a duplicated option line) is a note, not a void event",
              ev == [] and len(notes) == 1 and "glitch" in notes[0], (ev, notes))
        state(tmp / "persist", [("2026-10-30", 995.01, 0.0048), ("2026-11-10", 995.01, 0.0096),
                                ("2026-11-11", 995.01, 0.0096), ("2026-11-30", 995.01, 0.0096)])
        check("a doubling that stays is a void event", len(fc.events_between(date(2026, 10, 30), date(2026, 11, 30))[0]) == 1)
        state(tmp / "rollT", [("2026-10-30", 995.01, 0.0048), ("2026-11-30", 1100.0, 0.0048),
                              ("2026-12-01", 1100.0, 0.0048)])
        check("a roll first seen on the target close T is found (the next close confirms it)",
              any("option line changed" in e for _, e in fc.events_between(date(2026, 10, 30), date(2026, 11, 30))[0]))
        D_ = (date(2026, 10, 30), date(2026, 11, 30))
        state(tmp / "S3", [("2026-10-30", 995.01, 0.0048), ("2026-11-27", 995.01, 0.0024),
                           ("2026-11-30", 995.01, 0.0048), ("2026-12-01", 995.01, 0.0024)])
        check("a real halving on T-1 followed by one bad file on T is still a void event (glitch not confirmed)",
              len(fc.events_between(*D_)[0]) >= 1, fc.events_between(*D_))
        state(tmp / "S4", [("2026-10-30", 995.01, 0.0048), ("2026-11-30", 995.01, 0.0024),
                           ("2026-12-01", 995.01, 0.0048)])
        check("a real halving ON T followed by one bad file on T+1 is still a void event",
              len(fc.events_between(*D_)[0]) >= 1, fc.events_between(*D_))
        state(tmp / "rollT_only", [("2026-10-30", 995.01, 0.0048), ("2026-11-30", 1100.0, 0.0048)])
        check("a roll seen only on T, before the next file, is an unconfirmed event, not silence",
              any("unconfirmed" in e for _, e in fc.events_between(*D_)[0]), fc.events_between(*D_))
        state(tmp / "glitch_t", [("2026-10-29", 995.01, 0.0048), ("2026-10-30", 995.01, 0.0096),
                                 ("2026-11-02", 995.01, 0.0048), ("2026-11-03", 995.01, 0.0048),
                                 ("2026-11-30", 995.01, 0.0048), ("2026-12-01", 995.01, 0.0048)])
        check("a confirmed glitch on the origin day itself is a note, not a false void the next day",
              fc.events_between(*D_)[0] == [] and len(fc.events_between(*D_)[1]) == 1, fc.events_between(*D_))
        gl = tmp / "glitch_cli"
        data_folder(gl / "data")
        (gl / "data" / "tables" / "xx_state.csv").write_text(
            "as_of,strike,expiry,cash_per_share,nav_published,contracts_per_share,shares_outstanding\n"
            "2026-10-30,995.01,2030-01-10,0.2474,26,0.0048,100000\n2026-11-10,995.01,2030-01-10,0.2474,26,0.0096,100000\n"
            "2026-11-11,995.01,2030-01-10,0.2474,26,0.0048,100000\n2026-11-12,995.01,2030-01-10,0.2474,26,0.0048,100000\n"
            "2026-11-30,995.01,2030-01-10,0.2474,27,0.0048,100000\n", encoding="utf-8")
        os.environ["DEFINEDTARGET_DATA"] = str(gl / "data")
        (gl / "store").mkdir()
        (gl / "store" / "FC1_2026-10-30.json").write_bytes(fc.canonical(rec0))
        fc.append_log(fc.forecast_entry(rec0, code={}), gl / "log.jsonl", now=datetime(2026, 11, 2, 15, tzinfo=timezone.utc))
        import contextlib as _cl, io as _io
        _buf = _io.StringIO()
        with _cl.redirect_stdout(_buf):
            cli.cmd_outcome(args(), gl / "log.jsonl", gl / "store")
        check("the data's notes are printed before the operator is asked to confirm", "glitch" in _buf.getvalue())
        root = tmp / "lost"
        data_folder(root / "data")
        os.environ["DEFINEDTARGET_DATA"] = str(root / "data")
        store, log = root / "store", root / "log.jsonl"
        store.mkdir()
        fc.append_log(fc.forecast_entry(rec0, code={}), log, now=datetime(2026, 11, 2, 15, tzinfo=timezone.utc))
        check("a logged forecast whose private file is lost is never recomputed (the command stops at once)",
              q(cli.cmd_forecast, args(), log, store) == 2 and not (store / "FC1_2026-10-30.json").exists())
        check("... and outcome says the file is missing instead of crashing",
              q(cli.cmd_outcome, args(no_events=True), log, store) == 2)
finally:
    if old_env is None:
        os.environ.pop("DEFINEDTARGET_DATA", None)
    else:
        os.environ["DEFINEDTARGET_DATA"] = old_env
check("D06: the forecast entry fingerprints the loaded input code too (parse, fetch, marks)",
      {"definedtarget/forward/parse.py", "definedtarget/forward/fetch.py"} <= set(fc.code_fingerprints()))

with tempfile.TemporaryDirectory() as tmp:
    prints = {}
    for eol in (b"\n", b"\r\n"):
        for f in fc.CODE_FILES:
            (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / f).write_bytes((fc.REPO / f).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", eol))
        prints[eol] = fc.code_fingerprints(tmp)
    import hashlib
    plain = {f: hashlib.sha256((fc.REPO / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in fc.CODE_FILES}
    check("the code fingerprints of an entry are those of the LF text, also in a copy with Windows line endings",
          prints[b"\n"] == prints[b"\r\n"] == plain, prints)

# Re-check of v0.3.0.1: extreme but real months are recorded, not refused
crash = fc.score(record, 26.0, 2.6, 778.0, 778.0 * 0.83)          # SPY -17% in a month (October 2008: -16.9%)
check("a -17% SPY month is scored: M1-M3's SPY PITs round to 0.0 (a valid rule 6 value), not refused",
      all(crash[m]["spy"] == 0.0 for m in ("M1", "M2", "M3")) and all(0.0 <= p[k] <= 1.0 for p in crash.values()
                                                                    for k in ("xx", "spy")), crash)
check("due marks an entry late after the deadline session's end, when given the time",
      fc.due(date(2026, 11, 3), Path(tempfile.gettempdir()) / "no_such_fc1_log.jsonl",
             now=datetime(2026, 11, 3, 21, 1, tzinfo=timezone.utc))[0][4] is True)
check("the saved forecast carries the code that computed it, and its log entry names that code",
      "code_sha256" in record and fc.forecast_entry(record)["code_sha256"] == record["code_sha256"])

# Regression (the first real FC1 run, 2026-11-02): the command loads the inputs, which fetch a fresh VIX file when no
# saved one holds the close, BEFORE it reads their provenance (the FC2 hook had swapped the two, and the run failed)
calls = []
saved = (fc.load_inputs, fc.input_provenance, fc.make_forecast, cli.fc2.active, fc.late_tables)
try:
    fc.late_tables = lambda t, *a, **k: None
    fc.load_inputs = lambda t, *a, **k: calls.append("inputs") or INP
    fc.input_provenance = lambda t, *a, **k: calls.append("provenance") or {}
    fc.make_forecast = lambda *a, **k: dict(record, origin="2026-10-30", target="2026-11-30")
    cli.fc2.active = lambda t: {}
    with tempfile.TemporaryDirectory() as tmp2:
        tmp2 = Path(tmp2)
        rc = q(cli.cmd_forecast, args(), tmp2 / "log.jsonl", tmp2 / "store")
    check("the forecast command loads the inputs (which may fetch the VIX) before it reads their provenance",
          rc == 0 and calls == ["inputs", "provenance"], (rc, calls))
finally:
    fc.load_inputs, fc.input_provenance, fc.make_forecast, cli.fc2.active, fc.late_tables = saved

# ------------------------------------------------------------------ audit of v0.3.1: which index file a forecast may read
# FC2 rule 3: "the newest Cboe file that holds t and that the project saved by the deadline of the entry". The deadlines
# are typed here from FC1 rule 7 (the end of the second session after t, 16:00 New York = 21:00 UTC in winter).
from definedtarget import curves, marks  # noqa: E402
from definedtarget.forward import external, fc2, fetch, parse, reconcile  # noqa: E402

real_capture = fetch.capture
UTC = timezone.utc


def index_text(rows):
    """A Cboe history: {close date: close, or "" for a blank}."""
    return ("DATE,OPEN,HIGH,LOW,CLOSE\n" + "".join(f"{d:%m/%d/%Y},,,,{c}\n" for d, c in rows.items())).encode()


def save_index(root, name, when, rows):
    """Save one copy of an index file as the capture does, at the time `when`."""
    return real_capture(external.CBOE.format(name), f"{name}_History.csv", "cboe", b"DATE,", root=root, now=when,
                        getter=lambda url: (200, {}, index_text(rows)))


class Web:
    """Stands in for fetch.capture: serves one file at one time, or fails as a dead network does; counts requests."""
    def __init__(self, rows=None, when=None):
        self.rows, self.when, self.asked = rows, when, []

    def __call__(self, url, name, source, prefix, root=None, **_k):
        self.asked.append(name)
        return save_index(root, name.replace("_History.csv", ""), self.when, self.rows) if self.rows else {
            "result": "network_error"}


NOV30, DEADLINE = date(2026, 11, 30), datetime(2026, 12, 2, 21, 0, 0, tzinfo=UTC)
LATE_RUN = datetime(2026, 12, 24, 22, 0, tzinfo=UTC)
check("the deadline of the 2026-11-30 forecast is 2026-12-02 21:00 UTC, as the manifest writes times",
      fc.deadline_utc(NOV30) == "2026-12-02T21:00:00Z")
with tempfile.TemporaryDirectory() as tmp:                 # S6-1, S6-2: the deadline counts, and the newest file before it
    for when, close in ((LATE_RUN, 31.0), (datetime(2026, 12, 1, 4, 14, tzinfo=UTC), 21.0),
                        (DEADLINE + timedelta(seconds=1), 30.0), (DEADLINE, 21.5)):
        save_index(tmp, "VIX", when, {NOV30: close})
    value, rec = fc.index_close("VIX", NOV30, tmp, now=LATE_RUN)
    check("FC2 rule 3: a late run reads the newest file saved by the deadline: not an older one, not one saved a second "
          "after it", (value, rec["fetched_utc"]) == (21.5, "2026-12-02T21:00:00Z"), (value, rec))
    check("... and M4's VIX is that one too, when it exists",
          fc._vix_closes(NOV30, tmp, fetch_vix=False)[0] == 21.5 and not fc.saved_late(rec, NOV30))
with tempfile.TemporaryDirectory() as tmp:                 # S5-3: no copy from before the deadline
    save_index(tmp, "VIX6M", datetime(2026, 12, 1, 4, 14, tzinfo=UTC), {date(2026, 11, 27): 20.0})
    save_index(tmp, "VIX6M", DEADLINE + timedelta(seconds=1), {NOV30: 30.0})
    save_index(tmp, "VIX6M", LATE_RUN, {NOV30: 31.0})
    web = Web()
    with mock.patch.object(fetch, "capture", web):
        raises("S5-3: a late run without a copy from before the deadline is refused, never served a later file",
               lambda: fc.index_close("VIX6M", NOV30, tmp, now=LATE_RUN),
               "no VIX6M file saved by the deadline of the entry (2026-12-02T21:00:00Z) holds a close for 2026-11-30")
        check("... and it downloads nothing: a fresh file would be a late file", web.asked == [])
        value, rec = fc.index_close("VIX6M", NOV30, tmp, now=LATE_RUN, late_ok=True)
    check("... only late_ok reads a later file, and the record says that it was saved late",
          value == 31.0 and fc.saved_late(rec, NOV30), (value, rec))
for when, serves, what in ((DEADLINE - timedelta(hours=1), True, "gives the close"),
                           (DEADLINE + timedelta(seconds=1), False, "does not count if it ends after the deadline")):
    with tempfile.TemporaryDirectory() as tmp:             # on time: one fresh copy
        save_index(tmp, "VIX3M", datetime(2026, 12, 1, 4, 14, tzinfo=UTC), {date(2026, 11, 27): 20.0})
        web = Web({NOV30: 22.6}, when)
        with mock.patch.object(fetch, "capture", web):
            try:
                got = fc.index_close("VIX3M", NOV30, tmp, now=DEADLINE - timedelta(hours=1))[0]
            except fc.NoClose:
                got = None
        check(f"on time, no copy holds the close: one download, which {what}",
              web.asked == ["VIX3M_History.csv"] and got == (22.6 if serves else None), (web.asked, got))
with tempfile.TemporaryDirectory() as tmp:                 # S5-6: a blank close is no close
    save_index(tmp, "VIX", datetime(2026, 12, 1, 4, 14, tzinfo=UTC), {NOV30: 21.0})
    save_index(tmp, "VIX", datetime(2026, 12, 1, 22, 11, tzinfo=UTC), {NOV30: "", date(2026, 12, 1): 20.0})
    save_index(tmp, "VIX", datetime(2026, 12, 2, 4, 14, tzinfo=UTC), {NOV30: 0.0, date(2026, 12, 1): 20.0})
    check("S5-6: a blank or zero close in newer files is no close: the newest file with a value counts",
          fc.index_close("VIX", NOV30, tmp, now=LATE_RUN)[0] == 21.0)
    save_index(tmp, "VIX3M", datetime(2026, 12, 1, 22, 11, tzinfo=UTC), {NOV30: ""})
    raises("... and a date with only a blank has no close",
           lambda: fc.index_close("VIX3M", NOV30, tmp, now=LATE_RUN), "holds a close for 2026-11-30")

# The refresh rule (S5-3): the daily run, a few seconds either side of 22:11 UTC, gets files that end at the session
# before. For every origin, each index must reach the disk with the origin's close before the deadline.
check("the forecast's four indices are the ones the capture watches", external.FORECAST_SERIES == tuple(fc2.INDICES))


def not_in_time(weekly_only=False):
    """[(origin, index, run second)] whose close no copy saved by the daily runs holds by the deadline."""
    lost = []
    for t, _T in fc.origins():
        first = date.fromordinal(t.toordinal() - 9)
        for second in (0, 10):
            taken = []                                     # (index, time, last close in the file)
            manifest = [{"url": external.CBOE.format(s), "result": "saved",
                         "fetched_utc": datetime(first.year, first.month, first.day, 22, 11, 4, tzinfo=UTC)
                         .strftime("%Y-%m-%dT%H:%M:%SZ")} for s in external.CBOE_SERIES]
            for d in nyse.sessions(date.fromordinal(first.toordinal() + 1), fc.deadline(t)):
                now = datetime(d.year, d.month, d.day, 22, 11, second, tzinfo=UTC)
                for src, name, url, _p, rule in external.series(now):
                    if src != "cboe":
                        continue
                    if external.due(manifest, url, now, "weekly" if weekly_only and "VIX1Y" not in name else rule):
                        manifest.append({"url": url, "result": "saved", "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ")})
                        taken.append((name.replace("_History.csv", ""), now, nyse.previous_session(d)))
            lost += [(t, i, second) for i in fc2.INDICES
                     if not any(n == i and last >= t and not fc.is_late(t, now) for n, now, last in taken)]
    return lost


late_ones = not_in_time()
check("S5-3: the daily runs alone save every index with the origin's close by the deadline, for all 39 origins",
      late_ones == [], late_ones[:5])
check("... which the weekly refresh did not (2026-12-31, runs at 22:11:10)",
      {(date(2026, 12, 31), i, 10) for i in ("VIX", "VIX3M", "VIX6M")} <= set(not_in_time(weekly_only=True)))
quiet = {n: r for _, n, _, _, r in external.series(datetime(2026, 12, 15, 22, 11, tzinfo=UTC))}
check("outside those days the VIX, VIX3M and VIX6M stay weekly, and VIX1Y comes with every run",
      [quiet[f"{i}_History.csv"] for i in ("VIX", "VIX3M", "VIX6M", "VIX1Y")] == ["weekly"] * 3 + ["every_run"], quiet)

# ------------------------------------------------------------------ audit of v0.3.1: the forecast command when things fail
OCT30, EARLY, AFTER = date(2026, 10, 30), datetime(2026, 11, 2, 19, 31, tzinfo=UTC), datetime(2026, 12, 1, 4, 14, tzinfo=UTC)
ON_TIME = {"VIX": 17.5, "VIX3M": 18.5, "VIX6M": 19.5, "VIX1Y": 20.5}


def fake_model(inp, T, indices, params, npaths):
    """A cheap FC2 model: what counts here is which closes reach it."""
    return {"growth_levels": lv, "spy_levels": lv, "state": [0.01, 0.02], "indices": dict(indices), "params": dict(params)}


real_late_tables = fc.late_tables


def command(root, late_only=(), before=None, model=fake_model, tables=lambda t: None, **kw):
    """Run the forecast command for 2026-10-30 on a made-up data folder, late and without a network. Every index has a
    copy from after the deadline (its close + 10); those not in late_only also have one from before it. before(root): a
    last change to the folder. tables: stands in for fc.late_tables (the made-up tables have no raw files). Returns (exit code, saved record or None, log entries, printout)."""
    if not (root / "data").exists():
        data_folder(root / "data")
        for name, close in ON_TIME.items():
            if name not in late_only:
                save_index(root / "data", name, EARLY, {OCT30: close})
            save_index(root / "data", name, AFTER, {OCT30: close + 10})
    os.environ["DEFINEDTARGET_DATA"] = str(root / "data")
    if before:
        before(root)
    out, command.web = _io.StringIO(), Web()
    with mock.patch.object(fetch, "capture", command.web), mock.patch.object(fc2, "model_record", model), \
            mock.patch.object(fc, "late_tables", tables), _cl.redirect_stdout(out):
        code = cli.cmd_forecast(args(paths=2048, **kw), root / "log.jsonl", root / "store")
    f = root / "store" / "FC1_2026-10-30.json"
    return code, json.loads(f.read_bytes()) if code == 0 else None, fc.read_log(root / "log.jsonl"), out.getvalue()


def early_file(root, name):
    return root / "data" / "raw" / "cboe" / "2026-11-02" / f"{name}_History.csv"


def with_forecast(r):
    return sorted(m for m in r["models"] if "void" not in r["models"][m])


ALL, FOUR = ["M1", "M2", "M3", "M4", "M5", "M6"], ["M1", "M2", "M3", "M4"]
try:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        code, ctrl, log, out = command(tmp / "control")
        check("control: a late run with copies from before the deadline uses them for all six models",
              code == 0 and with_forecast(ctrl) == ALL and ctrl["inputs"]["vix"] == 17.5
              and ctrl["models"]["M5"]["indices"] == {k: v / 100 for k, v in ON_TIME.items()}
              and log[0]["models"] == ALL and "void" not in log[0] and log[0]["late"] is True, (code, out))
        check("... and its provenance has no sign of a late file",
              "saved_after_deadline" not in ctrl["provenance"]["vix"]
              and {p["fetched_utc_date"] for p in ctrl["provenance"]["fc2_indices"].values()} == {"2026-11-02"})

        code, r6, log, out = command(tmp / "vix6m", late_only=("VIX6M",))
        why = "no VIX6M file saved by the deadline of the entry (2026-11-03T21:00:00Z) holds a close for 2026-10-30"
        check("S5-3: VIX6M only in a file saved after the deadline: M5 and M6 are void, M1-M4 are recorded unchanged",
              code == 0 and with_forecast(r6) == FOUR and all(r6["models"][m] == ctrl["models"][m] for m in FOUR)
              and why in out and command.web.asked == [], (code, out))
        check("S5-7: ... and the public entry says so", log[0]["models"] == FOUR and log[0]["void"] == {"M5": why, "M6": why},
              log)

        code, _, log, out = command(tmp / "vix", late_only=("VIX",))
        check("S5-3: the VIX only in a file saved after the deadline: the command refuses, says why and how to go on, and "
              "records nothing", code == 2 and log == [] and not (tmp / "vix" / "store").exists() and "2026-12-01" in out
              and "--late-vix" in out and "FC1 rule 7" in out, (code, out))
        code, rv, log, out = command(tmp / "vix", late_vix=True)
        check("... with --late-vix (the owner's decision) M4 uses that file and says so; M5 and M6 stay void",
              code == 0 and rv["inputs"]["vix"] == 27.5 and rv["provenance"]["vix"]["saved_after_deadline"] is True
              and with_forecast(rv) == FOUR and "note: --late-vix" in out
              and all(rv["models"][m] == ctrl["models"][m] for m in ("M1", "M2", "M3")), (code, out))
        code, rf, _, _ = command(tmp / "flag", late_vix=True)
        check("... and the flag changes nothing when a copy from before the deadline exists",
              code == 0 and rf["models"] == ctrl["models"] and "saved_after_deadline" not in rf["provenance"]["vix"])
        code, _, log, out = command(tmp / "no_vix", before=lambda r: (r / "data" / "raw" / "manifest.jsonl").write_text(""))
        check("no VIX file at all and no network: one try, a clear refusal, nothing recorded", code == 2 and log == []
              and command.web.asked == ["VIX_History.csv"] and "no saved VIX file" in out, (code, out, command.web.asked))

        # The other inputs of a late run: the tables hold every file, also one saved after the deadline
        def raw(root, when, cash=14545.45, mark=50, spy=778.01, par=4.0, dividend=2.0):
            """Save the issuer's, the Treasury's and the dividend file for 2026-10-30 as a capture at `when` does."""
            def put(name, text):
                real_capture("https://example.invalid/" + name, name, "synthetic", None, root=root, now=when,
                             getter=lambda url: (200, {}, text.encode()))
            put("holdings_10302026.csv", ",".join(parse.HOLDINGS_COLUMNS) + "\n"
                f"11/02/2026,XX,4SPY  300110C00995010,x,Call,288,{mark},{288 * 100 * mark},99%,1454545.45,60000,6,\n"
                f"11/02/2026,XX,FGXXX,x,Cash,{cash},1,{cash},1%,1454545.45,60000,6,Y\n")
            put("xx_daily.csv", "Fund Ticker,Rate Date,NAV,Market Price\nXX,10/30/2026,24.24,24.24\n")
            put("daily_instrument_pricing.csv", "Fund Ticker,Rate Date,Daily Value\n"
                f"SPY,10/30/2026,{spy}\nSPX,10/30/2026,7795\n")
            put("par_yield_curve_2026.csv", "Date,1 Mo,6 Mo,1 Yr,2 Yr,3 Yr,5 Yr,10 Yr,30 Yr\n10/30/2026" + f",{par}" * 8 + "\n")
            (root / "external").mkdir(exist_ok=True)
            (root / "external" / "spy_dividends.csv").write_text("ex_date,amount\n" + "".join(
                f"{d},{dividend}\n" for d in ("2025-12-19", "2026-03-20", "2026-06-18", "2026-09-18")), encoding="utf-8")
            parse.snapshot_external(root, now=when)

        def rebuild(root):
            """Write the two tables from every saved file, as the daily routine does."""
            state = reconcile.fund_state(parse.load_holdings(root), parse.load_fund_daily(root))
            model = marks.model_daily(state, curves.load_treasury(root), marks.load_dividends(root), marks.load_spots(root))
            (root / "tables").mkdir(exist_ok=True)
            state.to_csv(root / "tables" / "xx_state.csv", index=False)
            model.to_csv(root / "tables" / "xx_model_daily.csv", index=False)
            return {**state.iloc[0].to_dict(), **model.iloc[0].to_dict()}

        def made(name, *captures):
            """(folder, its table row after each capture) for captures of raw files at the given times."""
            root = tmp / name / "data"
            root.mkdir(parents=True)
            rows = []
            for when, change in captures:
                raw(root, when, **change)
                rows.append(rebuild(root))
            return root, rows

        check("late tables: every file came by the deadline: nothing to report",
              fc.late_tables(OCT30, made("t_clean", (EARLY, {}))[0]) is None)
        check("... also when the same files came again after it", fc.late_tables(OCT30, made("t_same", (EARLY, {}),
                                                                                      (AFTER, {}))[0]) is None)
        check("... and a file revised BEFORE the deadline counts as the table does",
              fc.late_tables(OCT30, made("t_early", (EARLY, {}), (EARLY + timedelta(hours=2), {"mark": 51}))[0]) is None)
        for what, change, hit in (("the option mark", {"mark": 50.5}, {"iv_disc_0bp"}),
                                  ("the cash of the fund", {"cash": 14500.0}, {"cash_per_share"}),
                                  ("the SPY close", {"spy": 778.02}, {"spot", "forward", "iv_disc_0bp"}),
                                  ("the Treasury curve", {"par": 4.01}, {"zero_rate_T", "forward", "iv_disc_0bp"}),
                                  ("a dividend", {"dividend": 2.01}, {"forward", "iv_disc_0bp"})):
            root, (then, now_) = made("t_" + "_".join(what.split()), (EARLY, {}), (AFTER, change))
            got = fc.late_tables(OCT30, root)
            check(f"late tables: {what} was revised after the deadline: {', '.join(sorted(hit))}",
                  got is not None and got["deadline"] == "2026-11-03T21:00:00Z" and set(got["changed"]) == hit
                  and all(math.isclose(v[0], now_[k], rel_tol=1e-12) and math.isclose(v[1], then[k], rel_tol=1e-12)
                          for k, v in got["changed"].items()), got)
        got = fc.late_tables(OCT30, made("t_only", (AFTER, {}))[0])
        check("late tables: the files came only after the deadline: no value from before it", got is not None
              and "no holdings file for 2026-10-30" in got["missing"] and "changed" not in got, got)

        def index_files(root):
            for name, close in ON_TIME.items():
                save_index(root / "data", name, EARLY, {OCT30: close})

        made("c_late", (EARLY, {}), (AFTER, {"spy": 780.0}))
        code, _, log, out = command(tmp / "c_late", before=index_files, tables=real_late_tables)
        check("a late run whose SPY close was revised after the deadline: the command stops, shows both values and records "
              "nothing", code == 2 and log == [] and not (tmp / "c_late" / "store").exists()
              and "spot is 780 in the table and was 778.01" in out and "--late-tables" in out, (code, out))
        code, rt, log, out = command(tmp / "c_late", tables=real_late_tables, late_tables=True)
        check("... with --late-tables (the owner's decision) it uses the table, and the saved forecast shows both values",
              code == 0 and rt["inputs"]["spot"] == 780.0 and len(log) == 1
              and rt["provenance"]["tables_after_deadline"]["changed"]["spot"] == [780.0, 778.01], (code, out))
        check("... and the public entry holds none of these numbers", "778" not in json.dumps(log[0]["void"] if "void" in
              log[0] else {}) and "tables_after_deadline" not in json.dumps(log), log)
        made("c_clean", (EARLY, {}))
        code, rt, log, out = command(tmp / "c_clean", before=index_files, tables=real_late_tables)
        check("a late run on files from before the deadline needs no option and has no mark",
              code == 0 and "tables_after_deadline" not in rt["provenance"], (code, out))
        made("c_time", (EARLY, {}))
        code, rt, log, out = command(tmp / "c_time", before=index_files, tables=lambda t: 1 / 0, now=EARLY)
        check("a run on time does not need the comparison", code == 0 and log[0]["late"] is False, (code, out))

        # S5-2: whatever fails inside FC2, FC1 goes on
        def renamed(root):
            f = early_file(root, "VIX3M")
            f.write_bytes(f.read_bytes().replace(b"DATE,", b"Trade Date,", 1))

        def out_of_memory(*_a):
            raise MemoryError("could not allocate the paths")

        for case, how, model, kind in (("a raw file that is gone", lambda r: early_file(r, "VIX6M").unlink(), fake_model,
                                        "FileNotFoundError"),
                                       ("a renamed column", renamed, fake_model, "KeyError"),
                                       ("no memory for the FC2 paths", None, out_of_memory, "MemoryError")):
            root = tmp / kind
            code, rk, log, out = command(root, before=how, model=model)
            check(f"S5-2: {case} ({kind}): M1-M4 are recorded, M5 and M6 are void with the reason",
                  code == 0 and with_forecast(rk) == FOUR and all(rk["models"][m] == ctrl["models"][m] for m in FOUR)
                  and all(kind in rk["models"][m]["void"] for m in ("M5", "M6")), (code, out))
            public = json.dumps(log)
            check("... and the public entry names the kind of failure, with no path", log[0]["models"] == FOUR
                  and set(log[0]["void"]) == {"M5", "M6"} and kind in log[0]["void"]["M5"]
                  and tmp.name not in public and "History" not in public, log)

        # S5-8: a save is whole or absent
        root = tmp / "half"
        (root / "store").mkdir(parents=True)
        saved_file = root / "store" / "FC1_2026-10-30.json"
        whole = fc.canonical(ctrl)
        saved_file.write_bytes(whole[:len(whole) // 2])
        code, _, log, out = command(root)
        check("S5-8: half a saved forecast that was never logged: a clear message, nothing recorded, the file untouched",
              code == 2 and log == [] and "cut off" in out and saved_file.read_bytes() == whole[:len(whole) // 2],
              (code, out))
        saved_file.rename(saved_file.with_name("moved_away.json"))
        check("... and the step it names works: the next run records the month", command(root)[0] == 0)
        saved_file.write_bytes(whole[:len(whole) // 2])
        check("... and the outcome command asks for the backup, no traceback",
              q(cli.cmd_outcome, args(no_events=True), root / "log.jsonl", root / "store") == 2)
        folder = tmp / "writes"
        folder.mkdir()
        cli.write_once(folder / "a.json", b"first")
        raises("write_once never overwrites", lambda: cli.write_once(folder / "a.json", b"second"), "already exists")

        def power_cut(_fd):
            raise OSError("the power went out")

        with mock.patch.object(os, "fsync", power_cut):
            raises("a save that is cut off fails loudly", lambda: cli.write_once(folder / "b.json", b"half"), "power")
        check("... and leaves no file under the final name, whole or half",
              [f.name for f in folder.iterdir()] == ["a.json"] and (folder / "a.json").read_bytes() == b"first")
finally:
    if old_env is None:
        os.environ.pop("DEFINEDTARGET_DATA", None)
    else:
        os.environ["DEFINEDTARGET_DATA"] = old_env
