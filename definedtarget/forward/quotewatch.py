"""Outage guard for the listed-option captures (listed.py and strips.py): does each session hold the quotes we need?

Why: from the 2026-12-22 close on, the quote service answered "Quote data not found" for every option. Each reply was
still a "successful" reply, so the import filed it with zero quotes and nothing raised a STOP for three days.

What is judged, per capture and NYSE session
- The reading that counts: the first one inside protocol P2's window, as verdicts.py picks it. A good second reading
  does not repair a bad first one, because no verdict would see it. (If a protocol P3 is ever frozen, change this too.)
- The session is GOOD if that reading holds a two-sided quote for everything in NEEDS that is still under test on that
  date. Otherwise it is a dead session, for one of these causes:
    unknown      no option symbol is in the reply: the service does not know the symbols
    zero         the service knows the symbols but gives no usable quote (bid 0 and ask 0)
    stale        every quote repeats the session before: the feed is frozen
    partial      quotes arrived, but not all that a hypothesis needs; the message names what is missing
    late         every reading of that close was taken outside P2's window, so none counts
    unreadable   the saved reply does not parse
    absent       no reply arrived at all (the cloud capture or its import stopped)
- Early closes: the options stop trading at 13:15 New York time, so missing quotes say nothing about the feed (EXCUSED).
  Such a session is skipped: it neither starts, extends nor ends a run. "unknown" and "unreadable" still count.
- A session is judged from CAPTURE_DUE on (New York time), after the last capture of the day.

What is said
- One dead session at the end of the record gives a note. When a run reaches two sessions, or turns from missing parts
  into no quotes at all for two sessions, it gives a STOP. While it lasts, the STOP comes back on the first run of each
  week (Monday, UTC); on the other days the same words are a note. Both captures share one message.
- Silent: a data folder with fewer than MIN_RECORD sessions of a capture (a trial, not a daily capture), and a capture
  whose last hypothesis has had its last test date.

Not checked: whether the strikes of the grid still bracket each forward, and whether a quote's implied vol solves.
Reads data/raw only. It fetches nothing and writes nothing.
"""
import json
import math
from collections import Counter
from datetime import date, datetime, time, timezone

from .. import calendar
from . import fetch, listed, strips

CAPTURE_DUE = time(17, 0)                      # New York time; the cloud routine reads at about 16:20 and 16:28
STOP_AFTER = 2                                 # dead sessions in a row that turn the note into a STOP
MIN_RECORD = 5                                 # sessions on record before a capture counts as a daily one

# (what, hypothesis, no longer needed from this date on, the symbols, how many of them must be quoted). The dates: P1 lets a
# sample grow until three months after the review, and H9 counts events before 2027-10-14.
_CALL = listed.option_symbol
_GRID = {code: tuple(strips.option_symbol(code, k) for k in strips.STRIKES) for code in strips.EXPIRIES}
NEEDS = {
    "tradingview_chain": (
        ("the 10,000 strike", "H9", date(2027, 10, 14), (_CALL(10000),), 1),
        ("the 10,000 strike", "H13", date(2027, 7, 15), (_CALL(10000),), 1),
        ("the 10,000 strike", "H17", date(2027, 7, 15), (_CALL(10000),), 1),
        ("the 9,600 and 10,400 strikes", "H19", date(2027, 7, 15), (_CALL(9600), _CALL(10400)), 2)),
    "tradingview_strips": (
        ("the Dec-2029 strikes", "H20", date(2027, 7, 16), _GRID["291221"], 2),      # a vol at the forward takes two
        ("the Dec-2029 strikes", "H21", date(2027, 7, 16), _GRID["291221"], 2),
        ("the Dec-2028 strikes", "H21", date(2027, 7, 16), _GRID["281215"], 2),
        ("the Dec-2027 strikes", "H21", date(2027, 7, 16), _GRID["271217"], 2))}
FEEDS = (("tradingview_chain", "Dec-2029 calls", listed), ("tradingview_strips", "three-expiry strike grid", strips))
CAUSES = {"unknown": "symbols unknown to the service", "zero": "symbols known but every quote is zero or one-sided",
          "stale": "every quote repeats the session before", "late": "read outside protocol P2's window",
          "unreadable": "saved reply unreadable", "absent": "no capture arrived"}
EXCUSED = ("zero", "stale", "partial", "late", "absent")       # causes that an early close explains


def needs_on(folder, session):
    return [n for n in NEEDS[folder] if session < n[2]]


def counted_reading(folder):
    """(text of the first reading inside P2's window, None) or (None, the cause) for one session's folder."""
    late = odd = False
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            read_utc = datetime.strptime(path.stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:                                     # a name that is no read time: verdicts.py skips it too
            odd = True
            continue
        if not listed.close_for(read_utc)[1]:
            late = True
            continue
        try:
            return path.read_text(encoding="utf-8"), None
        except ValueError:                                     # bytes that are no text
            return None, "unreadable"
    return None, "late" if late else "unreadable" if odd else "absent"


def usable_quotes(module, text):
    """{option symbol: (bid, ask)} with real numbers only (a NaN is no quote)."""
    return {s: q for s, q in module.parse(text)[0].items()
            if s not in module.REFERENCE and all(map(math.isfinite, q))}


def judge_session(module, base, session):
    """(cause, what is missing, hypotheses that lose the session). cause: 'good' or a cause from the list above."""
    needs = needs_on(base.name, session)
    everything = [n[1] for n in needs]
    text, cause = counted_reading(base / session.isoformat())
    if cause:
        return cause, [], everything
    try:
        quotes = usable_quotes(module, text)
        rows = json.loads(text)["data"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return "unreadable", [], everything
    if not quotes:
        return ("zero" if any(s not in module.REFERENCE for s in rows) else "unknown"), [], everything
    lost = [n for n in needs if sum(s in quotes for s in n[3]) < n[4]]
    if lost:
        return "partial", [n[0] for n in lost], [n[1] for n in lost]
    before, _ = counted_reading(base / calendar.previous_session(session).isoformat())
    try:
        frozen = before is not None and usable_quotes(module, before) == quotes
    except (ValueError, KeyError, TypeError, AttributeError):
        frozen = False
    return ("stale", [], everything) if frozen else ("good", [], [])


def last_due_session(now):
    """The latest NYSE session whose captures should have arrived by `now`."""
    ny = now.astimezone(listed.NEW_YORK)
    if calendar.is_session(ny.date()) and ny.time() >= CAPTURE_DUE:
        return ny.date()
    return calendar.previous_session(ny.date())


def dead_run(root, folder, module, now):
    """([(session, cause, what, hypotheses)] of the dead sessions at the end of the record, newest first; last good
    session or None). None if this is no daily capture, or if nothing needs it any more."""
    from .forecast import is_early_close

    base = fetch.data_dir(root) / "raw" / folder
    days = []
    for p in base.iterdir() if base.is_dir() else []:
        try:
            days.append(date.fromisoformat(p.name))
        except ValueError:
            continue
    dead, s = [], last_due_session(now)
    if len(days) < MIN_RECORD or not needs_on(folder, s):
        return None
    while s >= min(days):
        cause, what, hypotheses = judge_session(module, base, s)
        if cause == "good":
            return dead, s
        if not (is_early_close(s) and cause in EXCUSED):
            dead.append((s, cause, what, hypotheses))
        s = calendar.previous_session(s)
    return dead, None


def _reached(run, last_run):
    """Did this run (newest first) reach STOP_AFTER sessions since the routine last ran?"""
    if len(run) < STOP_AFTER:
        return False
    due = datetime.combine(run[-STOP_AFTER][0], CAPTURE_DUE, listed.NEW_YORK)
    return last_run is None or due > last_run


def _words(run, good):
    """What happened, without the capture's name."""
    counts = Counter("no usable quote for " + " and ".join(dict.fromkeys(what)) if cause == "partial" else CAUSES[cause]
                     for _, cause, what, _ in run)
    causes = next(iter(counts)) if len(counts) == 1 else ", ".join(f"{c}: {k}" for c, k in counts.items())
    return (f"{len(run)} session{'s in a row' if len(run) > 1 else ''}, {causes}; last good close "
            f"{good or 'none on record'}, latest dead close {run[0][0]}")


def _message(runs):
    """One line for all the captures given; captures with the same story share it."""
    told = {}
    for label, dead, good in runs:
        labels, hypotheses = told.setdefault(_words(dead, good), ([], []))
        labels.append(label)
        hypotheses += [h for _, _, _, hs in dead for h in hs]
    return "option quotes missing: " + "; ".join(
        f"{' and '.join(labels)}: {words} (affects {', '.join(sorted(set(hs), key=lambda h: int(h[1:])))})"
        for words, (labels, hs) in told.items())


def check(root=None, now=None, last_run=None):
    """(notes, stops) for the daily routine. last_run: when the routine last ran on an earlier UTC day (a datetime); if it
    is not known, every run of STOP_AFTER sessions or more gives its STOP."""
    now = now or datetime.now(timezone.utc)
    short, long, stop = [], [], False
    for folder, label, module in FEEDS:
        run = dead_run(root, folder, module, now)
        if run is None or not run[0]:
            continue
        dead, good = run
        (long if len(dead) >= STOP_AFTER else short).append((label, dead, good))
        total = []                                             # the newest sessions without any use at all
        for d in dead:
            if d[1] == "partial":
                break
            total.append(d)
        stop |= _reached(dead, last_run) or _reached(total, last_run)
    # The weekly reminder: the first run of a new ISO week (it starts on Monday) while a run goes on.
    stop |= last_run is not None and last_run.isocalendar()[:2] != now.isocalendar()[:2]
    notes = [_message(short)] if short else []
    if long:
        if stop:
            return notes, [_message(long)]
        notes.append(_message(long) + "; the STOP comes back on Monday")
    return notes, []
