"""Closure watch: does a new SEC filing of the fund's trust concern XX, or announce a liquidation?

XX is small, and its issuer closes small funds. A fund announces a closure, a reverse split or a new target in a filing
(usually a short 497 supplement, a "sticker"), so once a day this module reads the filing list of Roundhill ETF Trust.

What one run does
1. Fetch the trust's filing list from SEC and save it like every other source: once per UTC day, and a second time only
   if a later run that day comes LIST_HOURS or more after the first.
2. Pick the filings whose form can carry such news. ROUTINE names the forms that cannot (portfolio reports, delays of
   funds not launched yet, listing certificates). Every other form counts, so a form never seen before is read, not
   ignored. The start is the fund's launch, or 90 days before the first saved list if that is later.
3. Fetch and save the main document of each picked filing not saved yet, at most DOCS_PER_DAY a day: the forms that can
   end a fund first, the yearly prospectus updates (YEARLY) last, newest first within each group.
4. Search the saved text. Most filings are for sister funds, and a sister fund's documents do not name XX, so:
   - the text names XX (name, CUSIP or ticker), or addresses every series of the trust: STOP;
   - the text announces the liquidation of other funds: one STOP for all of them together, or a note if the filing was
     already old when read (the backlog of the first runs);
   - anything else: a line in the list of new filings only.
   A STOP shows on the UTC day the document was read. News of a closure, a split or a roll of XX shows for a week.
   Words such as "liquidation" also stand in the standard text of every prospectus. So only announcements count
   (LIQUIDATION), and only in a short document or next to the Board's decision.
5. Forms that delist or deregister (25, 15, N-8F) and an 8-K give a STOP at once, read or not.

When it cannot see (SEC refuses, the network fails, the format changed, a document has no text)
- A NEW filing that this run cannot read gives a STOP with its link on that day: it may be the notice about XX.
- Everything unseen stays in a note every day, and at most once a week a STOP asks for a check by hand: for the list,
  after each full week without one; for documents, on the first run of a week (Monday, UTC) once one has been unread for
  BLIND_DAYS. One clock for all documents: with a clock for each, a backlog gave a "weekly" STOP every day.

SEC asks automated clients to name a contact. This project does not: it sends its own generic User-Agent (fetch.py) and
never a name or an address, and it never poses as a browser. On 2026-12-24 SEC's data server accepted that client. If
SEC refuses it later, the watch reports that and stops asking for the day.
"""
import html
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from . import fetch

SOURCE = "sec"
URGENT = "SEC filing "                                    # a STOP that starts so may be about XX: routine.py puts it first
CIK = 1976517                                             # Roundhill ETF Trust
FEED_NAME = "submissions_CIK0001976517.json"
FEED_URL = "https://data.sec.gov/submissions/CIK0001976517.json"
ARCHIVE = f"https://www.sec.gov/Archives/edgar/data/{CIK}/"
BY_HAND = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={CIK:010d}&type=497"
LAUNCH = date(2026, 10, 1)
LOOKBACK_DAYS = 90
DOCS_PER_DAY = 8                                          # the record is 40 in one day (2026-05-01, all yearly 497K)
LIST_HOURS = 12                                           # a list this old is asked for again, also on the same day
REPEAT_DAYS = 7                                           # news of a closure, split or roll of XX stays a STOP this long
FRESH_DAYS = 14                                           # a sister fund's liquidation filed earlier is only a note
BLIND_DAYS = 7                                            # blind this long: the weekly reminder starts
GIVE_UP_DAYS = 35                                         # a document never readable: requests and reminders end
SHORT = 30_000                                            # characters; a supplement is shorter, a prospectus is longer

ROUTINE = {"NPORT-P", "NPORT-EX", "N-PX", "N-CEN", "N-CSR", "N-CSRS", "24F-2NT", "485BXT", "485APOS", "497J", "8-A12B",
           "CERT", "CORRESP", "UPLOAD", "AW", "POS EX", "40-17G", "APP ORDR", "3", "4", "5"}
HARD = {"25", "25-NSE", "15-12B", "15-12G", "15-15D", "N-8F", "N-8F ORDR", "N-8F NTC", "8-K"}
DELISTING = {"25", "25-NSE"}                              # one class of shares each: the text says which fund
YEARLY = {"497K", "485BPOS"}                              # prospectus updates, filed for many funds at once: read last
SPY_CALL_FUNDS = "TPAY, XDTE or XPAY"                     # sister funds whose SPY calls H5 reads (holdings of 2026-12-23)

KEYS = ("accessionNumber", "filingDate", "form", "primaryDocument")

# The fund's own SAI also writes the name as "S&P 500 10,000 Target 2030". Compared without spaces, marks and commas.
XX_NAMES = re.compile(r"target100002030|(?<!\d)(?:500)?10000target2030|77926y823")
XX_TICKER = re.compile(r"\([^()]{0,30}\bXX\s*\)|\b(?:[Tt]icker|TICKER|[Ss]ymbol|SYMBOL)\b[^.]{0,60}\bXX\b")
EVERY_FUND = re.compile(r"(?i)\b(each|every|all)( of the)? (series|funds?)\b(?: (?:of|in) |[^.]{0,80}\beach,? a series of )"
                        r"(the )?(roundhill etf )?trust\b")
BOARD_DECISION = (r"(?:board|trustees|adviser)\b[^.]{0,200}\b(?:approved|determined|authorized|voted|decided|concluded)"
                  r"\b[^.]{0,250}\b(?:liquidat\w+|dissol\w+|wind(?:ing)?[- ](?:up|down)|"
                  r"(?:closure|closing|termination) of (?:the|each|such) (?:fund|series))")
DECISION = re.compile("(?i)" + BOARD_DECISION)
LIQUIDATION = re.compile(
    "(?i)" + BOARD_DECISION + r"|plan of (?:liquidation|termination|dissolution)|liquidation (?:date|of the funds?\b)"
    r"|liquidating distribution|last day of trading"
    r"|\bfunds?\b[^.]{0,80}\b(?:will|shall) (?:be )?(?:liquidate[d]?|closed?|terminated?|cease (?:trading|operations))\b")
ROLL_OR_SPLIT = re.compile(r"(?i)reverse (?:share |stock )?split|share split|stock split|new defined target"
                           r"|chang\w+[^.]{0,60}\bname\b|\bname\b[^.]{0,60}\bchang\w+|special distribution|reorganiz\w+")
REFUSED = (b"Undeclared Automated Tool", b"Request Rate Threshold Exceeded")   # SEC's block pages


# ------------------------------------------------------------------ reading (pure)

def parse_feed(body):
    """The filings in SEC's list, newest first: dicts of KEYS, dates as dates. ValueError if the format changed."""
    try:
        d = json.loads(body)
        if int(d["cik"]) != CIK:
            raise ValueError(f"the list is for CIK {d['cik']}")
        r = d["filings"]["recent"]
        cols = [r[k] for k in KEYS]
        if not cols[0] or len({len(c) for c in cols}) != 1:
            raise ValueError("empty or uneven columns")
        rows = [dict(zip(KEYS, v)) for v in zip(*cols)]
        for f in rows:
            f["filingDate"] = date.fromisoformat(f["filingDate"])
            if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", f["accessionNumber"]):
                raise ValueError("odd accession number")
            if not isinstance(f["form"], str) or not isinstance(f["primaryDocument"], (str, type(None))):
                raise ValueError("a form or a document name that is no text")
    except (KeyError, TypeError, AttributeError, ValueError) as err:
        raise ValueError(f"SEC's filing list changed its format ({type(err).__name__}: {err})") from None
    return rows


def base_form(form):
    return form.removesuffix("/A").strip()                # an amendment counts as its form


def doc_url(f):
    """The filing's main document, or its full text file if the list names no document."""
    folder = f"{ARCHIVE}{f['accessionNumber'].replace('-', '')}/"
    doc = f["primaryDocument"]
    return folder + (doc if re.fullmatch(r"[\w.\-]+(/[\w.\-]+)*", doc or "") else f"{f['accessionNumber']}.txt")


def doc_name(f):
    return f"{f['accessionNumber']}_{doc_url(f).rsplit('/', 1)[1]}"


def plain_text(body):
    t = body.decode("utf-8", errors="replace")
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^<>]*>", " ", t)))


def classify(body):
    """(who, news) for one document. who: 'XX', 'every fund', 'other', or None if the text cannot be searched (every
    document of this trust names Roundhill: a scan, a PDF or a changed format does not). news: 'liquidation',
    'split or roll' or None."""
    text = plain_text(body)
    squeezed = re.sub(r"[^a-z0-9]", "", text.lower())
    if "roundhill" not in squeezed:
        return None, None
    short = len(text) <= SHORT
    who = "XX" if XX_NAMES.search(squeezed) or XX_TICKER.search(text) else \
        "every fund" if short and EVERY_FUND.search(text) else "other"
    news = "liquidation" if (LIQUIDATION if short else DECISION).search(text) else \
        "split or roll" if short and ROLL_OR_SPLIT.search(text) else None
    return who, news


# ------------------------------------------------------------------ what the manifest says

def _day(rec):
    return date.fromisoformat(rec["fetched_utc"][:10])


def _ok(rec):
    return rec["result"] in ("saved", "unchanged")


def previous_run(root, now):
    """When the watch last ran on an earlier UTC day (a datetime), or None. Only the daily routine writes SEC records, so
    this also tells the option-quote guard what the user has already heard."""
    times = [r["fetched_utc"] for r in fetch.read_manifest(root) if r["source"] == SOURCE and _day(r) < now.date()]
    return datetime.strptime(max(times), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if times else None


def feeds(root, records):
    """([(date, filings)] of the newest list that parses and the newest one from an earlier day, first attempt date or
    None, error of the newest saved list or None)."""
    recs = sorted((r for r in records if r["url"] == FEED_URL), key=lambda r: r["fetched_utc"], reverse=True)
    out, error = [], None
    for r in recs:
        if not _ok(r) or (out and _day(r) == out[0][0]):
            continue
        try:
            rows = parse_feed((root / (r.get("path") or r["same_as"])).read_bytes())
        except (OSError, ValueError) as err:
            error = error or (None if out else str(err))
            continue
        out.append((_day(r), rows))
        if len(out) == 2:
            break
    return out, _day(recs[-1]) if recs else None, error


def to_read(filings, first_day):
    """The filings whose text matters: hard forms first, yearly updates last, newest first within each group."""
    start = max(LAUNCH, first_day - timedelta(days=LOOKBACK_DAYS))
    picked = [f for f in filings if f["filingDate"] >= start and base_form(f["form"]) not in ROUTINE]
    return sorted(picked, key=lambda f: (base_form(f["form"]) in HARD, base_form(f["form"]) not in YEARLY, f["filingDate"],
                                         f["accessionNumber"]), reverse=True)


# ------------------------------------------------------------------ fetching

def _getter(getter):
    """SEC may serve its block page with status 200: record that as the refusal it is."""
    def get(url):
        status, headers, body = getter(url)
        return (403 if status == 200 and any(p in body for p in REFUSED) else status), headers, body
    return get


def capture_all(root=None, now=None, getter=fetch.http_get, sleep=fetch.pause):
    """Fetch today's list and the documents not saved yet. Returns the manifest records this run wrote."""
    root = fetch.data_dir(root)
    now = now or datetime.now(timezone.utc)
    today, get, out = now.date(), _getter(getter), []

    def grab(url, name, prefix):
        records = fetch.read_manifest(root)
        out.append(fetch.capture(url, name, SOURCE, prefix, root=root, now=now, getter=get, records=records))
        sleep()
        return _ok(out[-1])

    records = fetch.read_manifest(root)
    recent = (now - timedelta(hours=LIST_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not any(r["url"] == FEED_URL and _ok(r) and _day(r) == today and r["fetched_utc"] > recent for r in records):
        if not grab(FEED_URL, FEED_NAME, b'{"cik"'):
            return out                                    # refused or unreachable: ask nothing more today
    records = fetch.read_manifest(root)
    lists, first, _ = feeds(root, records)
    if not lists:
        return out
    docs = [r for r in records if r["source"] == SOURCE and r["url"] != FEED_URL]
    tried = {r["url"] for r in docs}
    asked = {r["url"] for r in docs if _day(r) == today}
    done = {r["url"] for r in docs if _ok(r) or (today - _day(r)).days >= GIVE_UP_DAYS}
    queue = [f for f in to_read(lists[0][1], first) if doc_url(f) not in done | asked]
    queue.sort(key=lambda f: doc_url(f) in tried)         # never-tried ones first (the sort keeps the order otherwise)
    for f in queue[:max(0, DOCS_PER_DAY - len(asked))]:
        if not grab(doc_url(f), doc_name(f), None) and out[-1].get("status") != 404:
            break                                         # refused, or the network is down: stop asking
    return out


# ------------------------------------------------------------------ reporting

def _line(f):
    return f"{f['form']} filed {f['filingDate']}: {doc_url(f)}"


def _lines(filings):
    return "; ".join(_line(f) for f in filings[:3]) + (f"; and {len(filings) - 3} more" if len(filings) > 3 else "")


def report(root=None, now=None):
    """(notes, stops) from the saved files alone."""
    root = fetch.data_dir(root)
    today = (now or datetime.now(timezone.utc)).date()
    records = [r for r in fetch.read_manifest(root) if r["source"] == SOURCE]
    if not records:
        return [], []                                     # the watch never ran (nothing captured yet)
    notes, stops, no_list, blind = [], [], None, []       # no_list: blind for the list since; blind: [(since, filing)]
    last_run = max((_day(r) for r in records if _day(r) < today), default=today)

    lists, first, error = feeds(root, records)
    last_ok = lists[0][0] if lists else None
    if error or last_ok != today:
        attempts = [r for r in records if r["url"] == FEED_URL and _day(r) == today]
        why = error or ((attempts[-1].get("error") or f"{attempts[-1]['result']} {attempts[-1].get('status', '')}".strip())
                        if attempts else "not asked today")
        notes.append(f"closure watch: no new SEC filing list ({why}); last good list {last_ok or 'none'}")
        no_list = last_ok or first
    if not lists:
        return notes, _weekly(no_list, blind, today, last_run)

    filings = lists[0][1]
    relevant = to_read(filings, first)
    new_ids = set()
    if last_ok == today:                                  # list what is new since the last run
        if len(lists) == 1:
            notes.append(f"closure watch starts: {len(filings)} SEC filings on record, {len(relevant)} to read")
        else:
            known = {f["accessionNumber"] for f in lists[1][1]}
            new = [f for f in filings if f["accessionNumber"] not in known]
            read_me = {f["accessionNumber"] for f in relevant}
            new_ids = {f["accessionNumber"] for f in new}
            if new:
                forms = Counter(f["form"] for f in new)
                notes.append(f"{len(new)} new SEC filing(s) of the trust since {lists[1][0]}: "
                             + ", ".join(f"{k} x{n}" for k, n in sorted(forms.items())))
                notes += [f"new {_line(f)}" for f in new if f["accessionNumber"] in read_me]

    by_url = {}
    for r in sorted(records, key=lambda r: r["fetched_utc"]):
        by_url.setdefault(r["url"], []).append(r)
    refused = any(r["url"] != FEED_URL and _day(r) == today and not _ok(r) and r.get("status") != 404 for r in records)
    others, old_others, fresh, unread, waiting = [], [], [], [], 0
    for f in relevant:
        tries, form = by_url.get(doc_url(f), []), base_form(f["form"])
        got = next((r for r in tries if _ok(r)), None)
        who = news = None
        if got is not None:
            age = (today - _day(got)).days
            if age >= GIVE_UP_DAYS:                       # nothing below can speak any more: skip the search
                continue
            path = root / (got.get("path") or got["same_as"])
            who, news = classify(path.read_bytes()) if path.exists() else (None, None)
        if who is None:                                   # not read yet, or no text to search
            since = (today - _day(tries[0])).days if tries else 0
            if form in HARD and since < REPEAT_DAYS:
                stops.append(f"SEC filing of a form that can end a fund, not read yet; read it by hand: {_line(f)}")
            elif f["accessionNumber"] in new_ids and (tries or refused):     # not one that only waits for its turn
                fresh.append(f)
            elif not tries:
                waiting += 1
            elif since < GIVE_UP_DAYS:
                unread.append(f)
            if tries and since < GIVE_UP_DAYS:
                blind.append((_day(tries[0]), f))
            continue
        if form in HARD:
            if form != "8-K":
                news = "liquidation"
            if form not in DELISTING and who == "other":
                who = "every fund"                        # these forms are about the trust itself
        if who != "other":
            if age < (REPEAT_DAYS if news else 1):
                about = {"liquidation": " and speaks of a closure", "split or roll": " and speaks of a split, roll or new "
                         "name", None: ""}[news]
                names = "names XX" if who == "XX" else "concerns every fund of the trust"
                stops.append(f"SEC filing {names}{about}; read it, then docs/CLOSURE.md: {_line(f)}")
        elif news == "liquidation" and age < 1:
            (others if (_day(got) - f["filingDate"]).days <= FRESH_DAYS else old_others).append(f)
    if fresh:
        stops.append(f"SEC filing new, but not readable here ({len(fresh)}); open it and look for XX: " + _lines(fresh))
    if others:
        stops.append(f"{len(others)} SEC filing(s) announce the closure of other funds of the trust; XX is not named; check "
                     f"whether {SPY_CALL_FUNDS} is (H5 reads their SPY calls): " + _lines(others))
    if old_others:
        notes.append(f"{len(old_others)} older SEC filing(s) announced the closure of other funds; XX is not named: "
                     + _lines(old_others))
    if unread:
        notes.append(f"closure watch could not read {len(unread)} filing(s); read by hand: " + _lines(unread))
    if waiting:
        notes.append(f"closure watch: {waiting} relevant filing(s) still to read (at most {DOCS_PER_DAY} a day)")
    return notes, stops + _weekly(no_list, blind, today, last_run)


def _weekly(no_list, blind, today, last_run):
    """The STOP for what stayed unseen, at most one a week. Without a list, its own clock counts: the first run after each
    full BLIND_DAYS since the last good list. With a list, the first run of a new ISO week (it starts on Monday) counts,
    if a document has then been unread for BLIND_DAYS: one clock for all documents, whenever each of them was first asked."""
    old = [(since, f) for since, f in blind if (today - since).days >= BLIND_DAYS]
    if no_list is not None:
        if (today - no_list).days // BLIND_DAYS <= max(0, (last_run - no_list).days // BLIND_DAYS):
            return []
        what = f"SEC's filing list since {no_list}" + (f" and {len(old)} document(s)" if old else "")
    elif old and last_run.isocalendar()[:2] != today.isocalendar()[:2]:
        what = f"{len(old)} document(s), the first since {min(s for s, _ in old)}: {_lines([f for _, f in old])}"
    else:
        return []
    return [f"weekly reminder: the closure watch cannot see. Check by hand for a notice about XX: {BY_HAND} (not seen: {what})"]


def check(root=None, now=None, capture=True, getter=fetch.http_get, sleep=fetch.pause):
    """(notes, stops, manifest records) for the daily routine."""
    now = now or datetime.now(timezone.utc)
    records = capture_all(root, now, getter, sleep) if capture else []
    return *report(root, now), records
