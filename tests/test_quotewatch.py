"""Outage guard for the listed-option captures (forward/quotewatch.py): notes, STOPs and silences.

Synthetic replies only (no TradingView data). Times are written in UTC; New York is on standard time (UTC-5) here.
Every threshold is checked on both sides, and one mutation per boundary shows that these cases would notice a change.
"""
import json
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from unittest import mock

import pandas as pd
from _harness import check

from definedtarget import calendar, ledger, verdicts
from definedtarget.forward import closurewatch, listed, quotewatch, routine, strips

CHAIN, STRIPS = "tradingview_chain", "tradingview_strips"
MODULE = {CHAIN: listed, STRIPS: strips}


def at(day, hh=22, mm=10):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=timezone.utc)


def reply(folder, kind, day=date(2026, 12, 1)):
    """One saved reply. good: every call quoted, at prices that move with the day; frozen: the same prices every day;
    zero: bid and ask 0; nan: a bid that is no number; unknown: no call known; ("lacks", ...): these calls are not quoted;
    ("only", ...): no other call is."""
    options = [s for s in MODULE[folder].symbols() if s not in listed.REFERENCE]
    bid = 10.0 + day.toordinal() % 97
    good = {"bid": bid, "ask": bid + 1}
    row = {"zero": {"bid": 0, "ask": 0}, "nan": {"bid": float("nan"), "ask": 11.0}, "frozen": {"bid": 5.0, "ask": 6.0},
           "unknown": None}.get(kind if isinstance(kind, str) else "", good)
    data = {s: {**row, "close": None, "update_mode": "delayed_streaming_900"} for s in options} if row else {}
    if not isinstance(kind, str):
        for s in options:
            if (s in kind[1:]) == (kind[0] == "lacks"):
                data[s].update(bid=0, ask=0)
    data["SP:SPX"], data["AMEX:SPY"] = {"close": 7000.0}, {"close": 700.0}
    missing = [] if row else [{"symbol": s, "reason": "Quote data not found"} for s in options]
    return json.dumps({"success": True, "data": data, "missing": missing})


def record(root, folder, plan, text=None):
    """plan: {session: kind or None (no capture arrived) or {hour UTC: kind}}. Files them as store() does."""
    for day, kinds in plan.items():
        for hour, kind in (kinds if isinstance(kinds, dict) else {21: kinds}).items():
            if kind is None:
                continue
            d = Path(root) / "raw" / folder / day.isoformat()
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{day:%Y%m%d}T{hour:02d}2100Z.json").write_text(text or reply(folder, kind, day), encoding="utf-8")


def with_history(plan, sessions=5):
    """The plan after `sessions` good sessions, so that the capture counts as a daily one."""
    days, s = {}, min(plan)
    for _ in range(sessions):
        s = calendar.previous_session(s)
        days[s] = "good"
    return {**days, **plan}


def outcome(plan, now, folder=CHAIN, text=None, last_run=None, history=5):
    """(notes, stops) of the guard on a fresh data folder."""
    with tempfile.TemporaryDirectory() as tmp:
        record(tmp, folder, with_history(plan, history))
        if text:
            record(tmp, folder, plan, text)
        return quotewatch.check(tmp, now, last_run)


def verdict(plan, now, folder=CHAIN):
    n, s = outcome(plan, now, folder)
    return "STOP" if s else "note" if n else "silent"


D = date
MON, TUE, WED, THU, FRI = (D(2026, 12, d) for d in (7, 8, 9, 10, 11))

# 1. One dead session: a note. Two in a row: a STOP. The cause is named.
for folder in (CHAIN, STRIPS):
    for kind, words in (("unknown", "symbols unknown to the service"), ("zero", "symbols known but every quote is zero"),
                        (None, "no capture arrived"), ("nan", "every quote is zero")):
        n, s = outcome({MON: "good", TUE: kind}, at(TUE), folder)
        check(f"{folder}: one session '{kind}' gives a note and no STOP, with its cause and the last good close",
              len(n) == 1 and not s and words in n[0] and "last good close 2026-12-07" in n[0], (n, s))
        n, s = outcome({MON: "good", TUE: kind, WED: kind}, at(WED), folder)
        check(f"{folder}: two sessions in a row '{kind}' give a STOP that names the run and the last good close",
              len(s) == 1 and not n and words in s[0] and "2 sessions in a row" in s[0]
              and "last good close 2026-12-07" in s[0] and "2026-12-09" in s[0], (n, s))
others = [c for c in quotewatch.CAUSES.values()]
n, s = outcome({MON: "good", TUE: "unknown", WED: "unknown"}, at(WED))
check("a run with one cause names that cause only", sum(c in s[0] for c in others) == 1, s)
n, s = outcome({MON: "good", TUE: "zero", WED: None, THU: "unknown"}, at(THU))
check("different causes in one run add up to one STOP, and each cause is counted",
      len(s) == 1 and "3 sessions in a row" in s[0] and all(f"{quotewatch.CAUSES[c]}: 1" in s[0]
                                                            for c in ("zero", "absent", "unknown")), s)
check("a good session ends the run: dead, good, dead is only a note",
      verdict({MON: "unknown", TUE: "good", WED: "unknown"}, at(WED)) == "note")
check("a run that is over is silent", verdict({MON: "unknown", TUE: "unknown", WED: "good"}, at(WED)) == "silent")
WEEK = {d: "unknown" for d in (MON, TUE, WED, THU, FRI)}
n, s = outcome(WEEK, at(FRI), history=0)
check("a record that starts dead gives a STOP and says that no good close exists", "last good close none on record" in s[0], s)
del WEEK[MON]
check("fewer than five sessions on record are a trial, not a daily capture: silent", outcome(WEEK, at(FRI), history=0)
      == ([], []))
check("one trial capture stays silent for a year", all(outcome({MON: "good"}, at(MON) + timedelta(days=k), history=0)
                                                       == ([], []) for k in range(0, 365, 7)))
with tempfile.TemporaryDirectory() as tmp:
    record(tmp, CHAIN, with_history({MON: "good", TUE: "unknown", WED: "unknown"}))
    record(tmp, STRIPS, with_history({MON: "good", TUE: "good", WED: "good"}))
    n, s = quotewatch.check(tmp, at(WED))
    check("each capture is judged alone: the other one's good quotes do not hide a dead one",
          len(s) == 1 and "Dec-2029 calls" in s[0] and not n, (n, s))
    record(tmp, CHAIN, {TUE: {23: "good"}, WED: {23: "good"}})
    n, s = quotewatch.check(tmp, at(WED))
    check("a second reading does not repair a bad first one: verdicts.py counts the first",
          len(s) == 1 and set(verdicts.counted_listed(Path(tmp), None)["close_date"]) == set(with_history({MON: 0})), (n, s))
    record(tmp, STRIPS, {TUE: "unknown", WED: "unknown"})
    n, s = quotewatch.check(tmp, at(WED))
    check("two captures with the same story share one STOP",
          len(s) == 1 and not n and "Dec-2029 calls and three-expiry strike grid: 2 sessions" in s[0]
          and "(affects H9, H13, H17, H19, H20, H21)" in s[0], (n, s))
    record(tmp, STRIPS, {TUE: "good"})
    n, s = quotewatch.check(tmp, at(WED))
    check("a capture with one dead session stays a note beside the other one's STOP",
          len(s) == len(n) == 1 and "strike grid: 1 session" in n[0] and "strike grid" not in s[0], (n, s))

# 1b. Part of the quotes lost: the session counts by what each hypothesis needs, on both sides of each minimum.
C, G = listed.option_symbol, strips.option_symbol
GRID = {code: [G(code, k) for k in strips.STRIKES] for code in strips.EXPIRIES}
for folder, kind, words, hit in (
        (CHAIN, ("lacks", C(10000)), "no usable quote for the 10,000 strike;", "(affects H9, H13, H17)"),
        (CHAIN, ("lacks", C(9600)), "no usable quote for the 9,600 and 10,400 strikes;", "(affects H19)"),
        (CHAIN, ("lacks", C(10400)), "no usable quote for the 9,600 and 10,400 strikes;", "(affects H19)"),
        (CHAIN, ("only", C(8000)), "the 10,000 strike and the 9,600 and 10,400 strikes;", "(affects H9, H13, H17, H19)"),
        (CHAIN, ("only", C(9600), C(10000), C(10400)), None, None),
        (STRIPS, ("lacks", *GRID["291221"]), "no usable quote for the Dec-2029 strikes;", "(affects H20, H21)"),
        (STRIPS, ("lacks", *GRID["291221"][1:]), "no usable quote for the Dec-2029 strikes;", "(affects H20, H21)"),
        (STRIPS, ("lacks", *GRID["281215"][1:]), "no usable quote for the Dec-2028 strikes;", "(affects H21)"),
        (STRIPS, ("lacks", *GRID["271217"][1:]), "no usable quote for the Dec-2027 strikes;", "(affects H21)"),
        (STRIPS, ("lacks", *(s for g in GRID.values() for s in g[2:])), None, None)):
    n, s = outcome({MON: "good", TUE: kind}, at(TUE), folder)
    n2, s2 = outcome({MON: "good", TUE: kind, WED: kind}, at(WED), folder)
    title = f"{folder}, {kind[0]} {len(kind) - 1} call(s) from {kind[1]}: "
    if words is None:
        check(title + "silent, every hypothesis has what it needs", (n, s, n2, s2) == ([], [], [], []), (n, s, n2, s2))
    else:
        check(title + "a note, then a STOP, that name the part and the hypotheses",
              len(n) == len(s2) == 1 and not s and not n2 and words in n[0] and hit in n[0] and words in s2[0] and hit in s2[0],
              (n, s, n2, s2))
check("a frozen feed (the same quotes every session) is named from its second session on",
      verdict({MON: "frozen"}, at(MON)) == "silent" and verdict({MON: "frozen", TUE: "frozen"}, at(TUE)) == "note"
      and "every quote repeats the session before" in outcome({MON: "frozen", TUE: "frozen", WED: "frozen"}, at(WED))[1][0])

# 1c. The needs follow the verdict script and the frozen hypotheses; after the last test date a capture may end.
ends = {h: max(n[2] for ns in quotewatch.NEEDS.values() for n in ns if n[1] == h)
        for ns in quotewatch.NEEDS.values() for h in (n[1] for n in ns)}
review = {e["id"]: e["review_on"] for e in ledger.read() if e["kind"] == "hypothesis"}
want = {h: verdicts.add_months(verdicts.WINDOW_REVIEWS[h], 3) + timedelta(days=1) for h in ("H13", "H17", "H19")}
want |= {h: verdicts.add_months(date.fromisoformat(review[h]), 3) + timedelta(days=1) for h in ("H20", "H21")}
want["H9"] = verdicts.EVENT_FINAL
check("each hypothesis needs its quotes until the last close that can count for it", ends == want, (ends, want))
for folder, last in ((CHAIN, D(2027, 10, 13)), (STRIPS, D(2027, 7, 15))):
    plan = {calendar.previous_session(last): "unknown", last: "unknown"}
    check(f"{folder}: the outage still speaks for the last test date, {last}", verdict(plan, at(last), folder) == "STOP")
    after = calendar.next_session(last)
    check(f"{folder}: the owner may end the capture after it: silent", verdict({**plan, after: None}, at(after), folder)
          == "silent")
n, s = outcome({D(2027, 7, 15): "good", D(2027, 7, 16): ("lacks", C(9600)), D(2027, 7, 19): "zero"}, at(D(2027, 7, 19)))
check("after 2027-07-14 the calls count for H9 alone", len(n) == 1 and "1 session" in n[0] and "(affects H9)" in n[0], (n, s))

# 1d. When the STOP speaks: as a run reaches two sessions, when it turns into a full outage, and once a week after that.
def spoken(plan, days, gap=1):
    """'S', 'n' or '.' per day, each run knowing when the last one was."""
    out = ""
    for d in days:
        n, s = outcome({k: v for k, v in plan.items() if k <= d}, at(d), last_run=at(d) - timedelta(days=gap))
        out += "S" if s else "n" if n else "."
    return out


def days_from(first, k):
    return [first + timedelta(days=i) for i in range(k)]


long = {d: "unknown" for d in calendar.sessions(TUE, D(2027, 1, 8))}
got = spoken({MON: "good", **long}, days_from(MON, 28))         # Monday 2026-12-07 to Sunday 2027-01-03
check("a long outage: note, STOP on the second session, then a STOP on each Monday and notes between",
      got == ".nSnnnn" + "Snnnnnn" * 3, got)
n, s = outcome({MON: "good", TUE: "unknown", WED: "unknown", THU: "unknown"}, at(THU), last_run=at(WED))
check("the note between two STOPs says that the outage goes on and when the STOP comes back",
      not s and "3 sessions in a row" in n[0] and n[0].endswith("the STOP comes back on Monday"), (n, s))
run3 = {MON: "good", TUE: "unknown", WED: "unknown", THU: "unknown", FRI: "unknown"}
check("a STOP that fell due while the computer was off comes with the next run",
      outcome(run3, at(FRI), last_run=at(TUE))[1] and not outcome(run3, at(FRI), last_run=at(WED))[1])
check("a run just before 17:00 New York time had not seen the second session yet",
      outcome(run3, at(THU), last_run=at(WED, 21, 59))[1] and not outcome(run3, at(THU), last_run=at(WED, 22, 0))[1])
part = ("lacks", C(10000))
got = spoken({MON: "good", TUE: part, WED: part, THU: "unknown", FRI: "unknown"}, days_from(MON, 7))
check("missing parts that turn into a full outage give a second STOP in the same week", got == ".nSnSnn", got)

# 2. Silences: no listed captures at all, weekends, holidays, an early close.
with tempfile.TemporaryDirectory() as tmp:
    check("a user without listed captures hears nothing", quotewatch.check(tmp, at(FRI)) == ([], []))
    (Path(tmp) / "raw" / CHAIN / "not-a-date").mkdir(parents=True)
    check("a stray folder is not a capture", quotewatch.check(tmp, at(FRI)) == ([], []))
    check("the guard writes nothing", sorted(p.name for p in Path(tmp).rglob("*")) == ["not-a-date", "raw", CHAIN])
W25, TG, F27, M30 = D(2026, 11, 25), D(2026, 11, 26), D(2026, 11, 27), D(2026, 11, 30)
check("Thanksgiving: the last session was good, so silent", verdict({W25: "good"}, at(TG)) == "silent")
with tempfile.TemporaryDirectory() as tmp:                     # the cloud also reads on the holiday, filed under Wednesday
    record(tmp, CHAIN, with_history({W25: "good"}))
    (Path(tmp) / "raw" / CHAIN / "2026-11-25" / "20261126T212052Z.json").write_text(reply(CHAIN, "zero", TG), encoding="utf-8")
    check("a holiday reading with zeros, filed under the session before, changes nothing",
          quotewatch.check(tmp, at(TG)) == ([], []))
check("weekend: Friday was good, so Sunday is silent", verdict({FRI: "good"}, at(D(2026, 12, 13))) == "silent")
check("an early close alone, quotes zero: silent", verdict({W25: "good", F27: "zero"}, at(F27)) == "silent")
check("an early close alone, no capture: silent", verdict({W25: "good", F27: None}, at(F27)) == "silent")
check("the same zeros on a full session: a note", verdict({W25: "good", F27: "good", M30: "zero"}, at(M30)) == "note")
check("an early close between two dead sessions does not end the run",
      verdict({D(2026, 11, 24): "good", W25: "zero", F27: "zero", M30: "zero"}, at(M30)) == "STOP")
check("an early close does not extend a run either: one dead session before it stays a note",
      verdict({D(2026, 11, 24): "good", W25: "zero", F27: "zero"}, at(F27)) == "note")
check("unknown symbols count on an early close too (Christmas Eve 2026)",
      verdict({D(2026, 12, 21): "good", D(2026, 12, 22): "good", D(2026, 12, 23): "unknown", D(2026, 12, 24): "unknown"},
              at(D(2026, 12, 24))) == "STOP")

# 3. The time of day: a session counts from 17:00 New York time, after its last capture (22:00 UTC in winter).
run = {MON: "good", TUE: "unknown"}
check("16:59 New York: Wednesday's capture is not due yet, so only Tuesday counts", verdict(run, at(WED, 21, 59)) == "note")
check("17:00 New York: Wednesday's missing capture counts, so a STOP", verdict(run, at(WED, 22, 0)) == "STOP")
check("the daily run (22:05 or 23:05 UTC) comes after the due time in every month",
      all(quotewatch.last_due_session(datetime(2027, m, 10, 22, 5, tzinfo=timezone.utc)
                                      + timedelta(hours=1 if 4 <= m <= 9 else 0))
          == (D(2027, m, 10) if calendar.is_session(D(2027, m, 10)) else calendar.previous_session(D(2027, m, 10)))
          for m in range(1, 13)))

# 4. Readings that cannot count.
n, s = outcome({MON: "good", TUE: {14: "good"}, WED: {14: "good"}}, at(WED))
check("quotes read outside P2's window never count: a STOP that says so", len(s) == 1 and "outside protocol P2" in s[0], s)
n, s = outcome({MON: "x", TUE: "x"}, at(TUE), text="{broken")
check("a reply that does not parse is named, never fatal", len(s) == 1 and "unreadable" in s[0], (n, s))
n, s = outcome({MON: "x", TUE: "x"}, at(TUE), text='{"success": true, "data": {"SP:SPX": 7800.0}}')
check("a reply with rows of an unknown shape is named, never fatal", len(s) == 1 and "unreadable" in s[0], (n, s))
n, s = outcome({MON: "x", TUE: "x"}, at(TUE), text='{"success": true, "data": {"SP:SPX": {"close": null}}}')
check("a reply with an empty index close and no option gives a STOP too", len(s) == 1 and "symbols unknown" in s[0], (n, s))

# 5. The outage of December 2026, day by day (the shape of the real captures, no quotes copied).
dec = {D(2026, 12, 18): "good", D(2026, 12, 21): "good", D(2026, 12, 22): "unknown", D(2026, 12, 23): "unknown",
       D(2026, 12, 24): "unknown"}
seen = [verdict({k: v for k, v in dec.items() if k <= d}, at(d)) for d in dec]
check("the December 2026 outage: a note on 12-22, a STOP on 12-23 and after", seen == ["silent", "silent", "note", "STOP",
                                                                                     "STOP"], seen)

# 6. The routine passes the guard's STOP on, also when it has no fund data to report.
with tempfile.TemporaryDirectory() as tmp:
    record(tmp, CHAIN, with_history({MON: "good", TUE: "unknown", WED: "unknown"}))
    note, stops = routine.run(root=tmp, report_dir=Path(tmp) / "out", now=at(WED), capture=False)
    check("routine.run returns the outage STOP", any("symbols unknown to the service" in x for x in stops), stops)
    note, stops = routine.run(root=tmp, report_dir=Path(tmp) / "out", now=at(TUE), capture=False)
    check("routine.run prints the guard's note even when no close can be priced",
          any(x.startswith("- note: option quotes missing: Dec-2029 calls: 1 session,") for x in note), (note, stops))
    with mock.patch.object(quotewatch, "check", side_effect=RuntimeError("boom")):
        note, stops = routine.run(root=tmp, report_dir=Path(tmp) / "out", now=at(WED), capture=False)
    check("a guard that crashes gives a STOP and never takes the routine down",
          "option-quote guard failed (RuntimeError: boom)" in stops[-1], (note, stops))
    with mock.patch.object(closurewatch, "previous_run", return_value=at(WED)):
        note, stops = routine.run(root=tmp, report_dir=Path(tmp) / "out", now=at(WED, 23), capture=False)
    check("routine.run tells the guard when it last ran, so a STOP already given is a note",
          not any("option quotes" in x for x in stops) and any("the STOP comes back" in x for x in note), (note, stops))

    # The outage STOP stands behind every STOP about the fund itself: here a planted roll and a fund that cannot be priced.
    state = pd.DataFrame([{"as_of": WED, "strike": 1100.0, "expiry": D(2031, 1, 10), "contracts_per_share": 0.0048,
                           "flow_day": False, "nav_published": 10.0, "market_price": 10.0, "premium": 0.0,
                           "shares_outstanding": 1.0, "contracts": 1.0, "mark_text": "1", "mark_decimals": 0,
                           "cash_weight": 0.01, "lines_gap_usd": 0.0}])
    holdings = pd.DataFrame({"is_option": pd.Series([], dtype=bool), "opt_underlying": []})
    with mock.patch.object(routine.parse, "load_holdings", return_value=holdings), \
            mock.patch.object(routine.parse, "load_fund_daily", return_value=None), \
            mock.patch.object(routine.reconcile, "fund_state", return_value=state), \
            mock.patch.object(routine.reconcile, "failures", return_value=([], [])):
        note, stops = routine.run(root=tmp, report_dir=Path(tmp) / "out", now=at(WED), capture=False)
    check("a roll of XX stands before the outage in the list and in the note",
          stops[0].startswith("option line changed") and stops[-1].startswith("option quotes missing")
          and any(x.startswith("pricing refused") for x in stops[1:-1]) and note[-1] == "- STOP: " + stops[-1], (note, stops))

# 7. Mutations: each boundary moved by one step changes a case above, so the cases hold the boundary.
two = {MON: "good", TUE: "zero", WED: "zero"}
for value, plan, now, right in ((1, {MON: "good", TUE: "zero"}, at(TUE), "note"), (3, two, at(WED), "STOP")):
    with mock.patch.object(quotewatch, "STOP_AFTER", value):
        check(f"mutation: STOP_AFTER = {value} changes the verdict", verdict(plan, now) != right)
with mock.patch.object(quotewatch, "CAPTURE_DUE", time(16, 59)):
    check("mutation: a due time one minute earlier changes the 16:59 case", verdict(run, at(WED, 21, 59)) != "note")
with mock.patch.object(quotewatch, "CAPTURE_DUE", time(17, 1)):
    check("mutation: a due time one minute later changes the 17:00 case", verdict(run, at(WED, 22, 0)) != "STOP")
with mock.patch.object(quotewatch, "EXCUSED", ()):
    check("mutation: without the early-close rule the quiet early close speaks", verdict({W25: "good", F27: "zero"}, at(F27))
          != "silent")
with mock.patch.object(quotewatch, "EXCUSED", ("zero", "late", "absent", "unknown")):
    check("mutation: an early close that excuses unknown symbols changes the Christmas Eve case",
          verdict({D(2026, 12, 22): "good", D(2026, 12, 23): "unknown", D(2026, 12, 24): "unknown"},
                  at(D(2026, 12, 24))) != "STOP")
with mock.patch.object(quotewatch, "EXCUSED", ("zero", "stale", "late", "absent")):
    check("mutation: an early close that does not excuse missing parts speaks", verdict({W25: "good", F27: part}, at(F27))
          != "silent")
check("an early close with parts missing: silent", verdict({W25: "good", F27: part}, at(F27)) == "silent")
for value, sessions, right in ((4, 4, ([], [])), (6, 5, None)):
    plan = {d: "unknown" for d in calendar.sessions(MON, FRI)[:sessions]}
    before = outcome(plan, at(max(plan)), history=0)
    with mock.patch.object(quotewatch, "MIN_RECORD", value):
        after = outcome(plan, at(max(plan)), history=0)
    check(f"mutation: MIN_RECORD = {value} changes its case", before != after and (right is None or before == right))
