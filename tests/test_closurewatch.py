"""Closure watch (forward/closurewatch.py): SEC filings that may concern XX or announce a liquidation.

A fake SEC answers every request, so this test never touches the internet. The documents are made up: they copy the
shape of a supplement, not its words. Every threshold is checked on both sides, with one mutation per boundary.
"""
import importlib.util
import json
import re
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from _harness import ROOT, check, raises

from definedtarget.forward import closurewatch as cw
from definedtarget.forward import fetch, routine

D = date
DAY = D(2027, 2, 2)
LAUNCH = D(2026, 10, 1)


def filing(n, form, day, doc="a.htm"):
    return {"accessionNumber": f"0001398344-27-{n:06d}", "form": form, "filingDate": day.isoformat(),
            "primaryDocument": doc}


class Sec:
    """filings: newest first. docs: {accession: body or status code}."""

    def __init__(self, filings=(), docs=None):
        self.filings, self.docs, self.asked, self.feed = list(filings), docs or {}, [], None

    def add(self, n, form, day, body=None, doc="a.htm"):
        f = filing(n, form, day, doc)
        self.filings.insert(0, f)
        if body is not None:
            self.docs[f["accessionNumber"]] = body
        return f

    def __call__(self, url):
        self.asked.append(url)
        if url == cw.FEED_URL:
            if self.feed is not None:
                got = self.feed
            else:
                got = json.dumps({"cik": "0001976517", "name": "Roundhill ETF Trust", "filings": {"recent": {
                    k: [f[k] for f in self.filings] for k in cw.KEYS}}}).encode()
        else:
            got = next((v for k, v in self.docs.items() if k.replace("-", "") in url), 404)
        if isinstance(got, Exception):
            raise got
        return (got, {}, b"<html>refused</html>") if isinstance(got, int) else (200, {}, got)

    def doc_requests(self):
        return [u for u in self.asked if u != cw.FEED_URL]


def go(root, sec, day=DAY, hh=22, capture=True):
    """One run of the watch: (notes, stops, records)."""
    now = datetime(day.year, day.month, day.day, hh, 10, tzinfo=timezone.utc)
    return cw.check(root, now, capture=capture, getter=sec, sleep=lambda: None)


@contextmanager
def started(day=DAY - timedelta(days=1)):
    """A data folder whose watch ran once before, with one old routine filing on record."""
    with tempfile.TemporaryDirectory() as tmp:
        sec = Sec([filing(1, "485BXT", D(2027, 1, 4))])
        go(tmp, sec, day)
        sec.asked.clear()
        yield Path(tmp), sec


def page(text):
    return f"<html><body><p>Roundhill ETF Trust</p><p>{text}</p></body></html>".encode()


SISTER = page("Supplement for the Roundhill Example WeeklyPay ETF. The portfolio managers of the Fund have changed.")
XX_NOTICE = page("Supplement for the Roundhill S&amp;P 500<sup>&#174;</sup> Target 10,000 2030 ETF. The address changed.")
XX_CLOSURE = page("Roundhill S&amp;P 500 Target&nbsp;10,000 2030 ETF. The Board of Trustees approved a plan of liquidation.")
SISTER_CLOSURE = page("Roundhill Example ETF. The Board of the Trust has approved the liquidation of the Fund.")
LONG = "The Fund may find it hard to liquidate a position. The Trust or any series may be terminated by the Board. " * 400


# 1. Which text concerns XX, and what counts as news of a closure (made-up sentences; the fund's own names).
def cls(text):
    return cw.classify(page(text))


for text in ("S&amp;P 500&#174; Target 10,000 2030 ETF", "S&amp;P 500<sup>&reg;</sup> 10,000 Target 2030 ETF", "Shares (XX) fell",
             "the Fund (Cboe BZX: XX)", "Ticker: XX", "CUSIP 77926Y823", "Tar<b>get 10</b>,000\n2030"):
    check(f"names XX: {text!r}", cls(text)[0] == "XX", cls(text))
for text in ("Innovation-100 50,000 Target 2030 ETF", "Dow 110,000 Target 2030 ETF", "S&amp;P 500 Target 12,000 2031 ETF",
             "dated 20XX", "Section XX applies", "Example (XXI) ETF", "a new target of 10,000 in 2030"):
    check(f"does not name XX: {text!r}", cls(text)[0] == "other", cls(text))
for text in ("This supplement applies to each series of the Trust.", "all Funds of the Roundhill ETF Trust",
             "This supplement applies to each Fund listed in Appendix A, each a series of Roundhill ETF Trust."):
    check(f"a short notice to every fund concerns XX without its name: {text!r}", cls(text)[0] == "every fund", cls(text))
for text in ("Example A ETF and Example B ETF (each, a &#8220;Fund&#8221;), each a series of Roundhill ETF Trust.",
             "The Fund is a series of Roundhill ETF Trust.", "each Fund pays its fee. Example ETF, each a series of the Trust"):
    check(f"a notice to some named funds is not one to every fund: {text!r}", cls(text)[0] == "other", cls(text))
for text in ("The Board has determined to liquidate the Fund.", "a Plan of Liquidation", "The Fund will liquidate on May 1.",
             "The Trustees voted to approve the closure of the Fund.", "The last day of trading is May 1.",
             "The Fund will cease operations.", "The Board approved the winding up of the Fund."):
    check(f"announces a liquidation: {text!r}", cls(text)[1] == "liquidation", cls(text))
for text in ("The Fund may liquidate a position at a loss.", "The Trust or any series may be terminated at any time by the "
             "Board of Trustees.", "The Exchange will remove Fund Shares upon termination of the Fund.",
             "Orders arrive before the close of trading.", "The agreement will terminate upon its assignment."):
    check(f"standard text, no announcement: {text!r}", cls(text)[1] is None, cls(text))
check("a reverse split and a new target period are news", cls("a reverse stock split")[1] == "split or roll"
      and cls("the new Defined Target Period begins")[1] == "split or roll")
check("in a long prospectus only the Board's decision counts, not a phrase",
      cls(LONG + "a plan of liquidation; a reverse stock split; each series of the Trust.") == ("other", None)
      and cls(LONG + "The Board approved the liquidation of the Fund.") == ("other", "liquidation"))
for size, want in ((cw.SHORT, "liquidation"), (cw.SHORT + 1, None)):
    body = b"Roundhill plan of liquidation "
    body += b"x" * (size - len(body))
    check(f"a text of {size} characters counts as {'short' if want else 'long'}", cw.classify(body)[1] == want)
check("a document that never names Roundhill is unreadable, not clean", cw.classify(b"%PDF-1.7 ...") == (None, None))
check("a page of unclosed tags is read in linear time", cw.classify(b"Roundhill " + b"<" * 200_000)[0] == "other")

# 2. The filing list: its checks, links and names.
ok_body = Sec([filing(7, "497", DAY)])(cw.FEED_URL)[2]
check("a filing's link points into SEC's archive",
      cw.doc_url(cw.parse_feed(ok_body)[0])
      == "https://www.sec.gov/Archives/edgar/data/1976517/000139834427000007/a.htm")
for doc in ("", "../../x", "a b.htm", "https://evil.test/x", "a/../b"):
    f = cw.parse_feed(Sec([filing(7, "497", DAY, doc)])(cw.FEED_URL)[2])[0]
    good = cw.doc_url(f).startswith(cw.ARCHIVE + "000139834427000007/") and "/" not in cw.doc_name(f) \
        and ".." not in cw.doc_name(f)
    check(f"an odd document name {doc!r} never leaves the archive or the data folder", good, (cw.doc_url(f), cw.doc_name(f)))
for why, change in (("another trust", {"cik": "0000000001"}), ("no filings", {"filings": {}}), ("no cik", {"cik": None}),
                    ("a changed table", {"filings": {"recent": [1, 2]}})):
    raises(f"the list is refused: {why}", lambda c=change: cw.parse_feed(json.dumps({**json.loads(ok_body), **c})),
           "changed its format")
uneven = json.loads(ok_body)
uneven["filings"]["recent"]["form"].append("497")
raises("the list is refused: columns of different length", lambda: cw.parse_feed(json.dumps(uneven)), "changed its format")

for key, value in (("form", None), ("form", 497), ("primaryDocument", 5), ("filingDate", None), ("accessionNumber", None)):
    odd = json.loads(ok_body)
    odd["filings"]["recent"][key][0] = value
    raises(f"the list is refused: {key} = {value!r}", lambda o=odd: cw.parse_feed(json.dumps(o)), "changed its format")
odd = json.loads(ok_body)
odd["filings"]["recent"]["primaryDocument"][0] = None
check("a filing without a main document falls back to its full text file",
      cw.doc_url(cw.parse_feed(json.dumps(odd))[0]).endswith("/000139834427000007/0001398344-27-000007.txt"))

# 3. The first run: a note, the backlog of relevant forms since the launch, no alarm for old news of other funds.
with tempfile.TemporaryDirectory() as tmp:
    sec = Sec()
    sec.add(1, "497", D(2026, 9, 29), XX_NOTICE)                                  # before the launch: never read
    sec.add(2, "497", cw.LAUNCH, SISTER)
    sec.add(3, "485BXT", D(2026, 11, 5), SISTER_CLOSURE)                          # a routine form: never read
    sec.add(4, "497", D(2026, 11, 23), SISTER_CLOSURE)
    n, s, recs = go(tmp, sec, D(2026, 12, 25))
    check("first run: a note says that the watch starts", any("closure watch starts: 4 SEC filings on record, 2 to read" in x
                                                              for x in n), n)
    check("first run: only relevant forms since the launch are fetched", len(sec.doc_requests()) == 2, sec.asked)
    check("an old closure of a sister fund is a note, not a STOP", not s and any("1 older SEC filing(s) announced the closure "
                                                                               "of other funds" in x for x in n), (n, s))
    check("the list and the documents are saved like every other source, under 'sec'",
          len(recs) == 3 and all(r["source"] == "sec" and r["result"] == "saved" and (Path(tmp) / r["path"]).exists()
                                 for r in recs))
    sec.asked.clear()
    go(tmp, sec, D(2026, 12, 25), hh=23)
    check("a second run soon after asks SEC nothing", sec.asked == [], sec.asked)
    n, s, _ = go(tmp, sec, D(2026, 12, 26))
    check("the next day asks for the list once and for no document again", sec.asked == [cw.FEED_URL], sec.asked)
    check("a day with nothing new is silent", (n, s) == ([], []), (n, s))
with tempfile.TemporaryDirectory() as tmp:                                       # a later user: 90 days back, no further
    sec = Sec([filing(2, "497", DAY - timedelta(days=90)), filing(1, "497", DAY - timedelta(days=91))])
    go(tmp, sec)
    check("a watch started later reads 90 days back, not 91", len(sec.doc_requests()) == 1
          and "000002" in sec.doc_requests()[0], sec.asked)

for hh, minutes, want in ((14, 0, 1), (13, 59, 0)):                             # the first run is at 02:00
    with started() as (tmp, sec):
        early = datetime(2027, 2, 2, 2, 0, tzinfo=timezone.utc)
        cw.check(tmp, early, getter=sec, sleep=lambda: None)
        sec.add(12, "497", DAY, XX_CLOSURE)
        s = cw.check(tmp, early.replace(hour=hh, minute=minutes), getter=sec, sleep=lambda: None)[1]
        check(f"a second run {hh - 2} h {minutes} min after the first "
              f"{'asks for the list again and sees a notice filed in between' if want else 'does not ask for it again'}",
              len(s) == want and sec.asked.count(cw.FEED_URL) == 1 + want, (s, sec.asked))

# 4. New filings: sister funds stay quiet, XX and closures give a STOP with the link.
with started() as (tmp, sec):
    sec.add(10, "NPORT-P", DAY)
    sec.add(11, "NPORT-P", DAY)
    f = sec.add(12, "497", DAY, SISTER)
    n, s, _ = go(tmp, sec)
    check("a sister fund's supplement gives no STOP; the note lists the new filings and its link",
          not s and any("3 new SEC filing(s) of the trust since 2027-02-01: 497 x1, NPORT-P x2" in x for x in n)
          and any("000139834427000012/a.htm" in x for x in n) and len(n) == 2, (n, s))
with started() as (tmp, sec):
    sec.add(12, "497", DAY, XX_NOTICE)
    n, s, _ = go(tmp, sec)
    check("a supplement that names XX gives a STOP with its link",
          len(s) == 1 and "names XX;" in s[0] and "000139834427000012/a.htm" in s[0] and s[0].isascii(), s)
    check("... again in every run of that UTC day", len(go(tmp, sec, hh=23)[1]) == 1)
    check("... but without news of a closure it is quiet from the next day", go(tmp, sec, DAY + timedelta(days=1))[1] == [])
with started() as (tmp, sec):
    sec.add(12, "497", DAY, XX_CLOSURE)
    s = go(tmp, sec)[1]
    check("a closure notice for XX gives a STOP that says so and names docs/CLOSURE.md",
          len(s) == 1 and "names XX and speaks of a closure" in s[0] and "docs/CLOSURE.md" in s[0], s)
    for k, want in ((6, 1), (7, 0)):
        check(f"... {k} days later: {want} STOP(s)", len(go(tmp, sec, DAY + timedelta(days=k))[1]) == want)
with started() as (tmp, sec):
    for i in range(3):
        sec.add(12 + i, "497", DAY, SISTER_CLOSURE)
    n, s, _ = go(tmp, sec)
    check("three closures of other funds give ONE STOP that says XX is not named",
          len(s) == 1 and s[0].startswith("3 SEC filing(s) announce the closure of other funds") and "XX is not named" in s[0]
          and all(k in s[0] for k in ("TPAY", "XDTE", "XPAY", "H5")) and not s[0].startswith(cw.URGENT), s)
    check("... and are quiet the next day", go(tmp, sec, DAY + timedelta(days=1))[1] == [])
for back, stop in ((14, True), (15, False)):
    with started() as (tmp, sec):
        sec.add(12, "497", DAY - timedelta(days=back), SISTER_CLOSURE)
        n, s, _ = go(tmp, sec)
        check(f"another fund's closure filed {back} days before the reading: {'STOP' if stop else 'note'}",
              bool(s) == stop and any("older SEC filing" in x for x in n) != stop, (n, s))

# 5. Forms: hard forms speak at once, amendments count, a form never seen before is read.
with started() as (tmp, sec):
    sec.add(12, "N-8F", DAY, SISTER)
    check("a deregistration concerns every fund, whatever its text says",
          "concerns every fund of the trust and speaks of a closure" in go(tmp, sec)[1][0])
with started() as (tmp, sec):
    sec.add(12, "25-NSE", DAY, page("Removal of Roundhill Example ETF from listing"), "xslF25X02/primary_doc.xml")
    s = go(tmp, sec)[1]
    check("the delisting of another fund: one STOP, XX not named", len(s) == 1 and "other funds" in s[0], s)
with started() as (tmp, sec):
    sec.add(12, "25-NSE/A", DAY, page("Removal of S&amp;P 500 Target 10,000 2030 ETF"), "xslF25X02/primary_doc.xml")
    check("the delisting of XX (an amended form): a STOP that names XX", "names XX and speaks of a closure" in go(tmp, sec)[1][0])
with started() as (tmp, sec):
    sec.add(12, "8-K", DAY, 403)
    s = go(tmp, sec)[1]
    check("a hard form that cannot be read still gives a STOP with its link", len(s) == 1 and "not read yet" in s[0], s)
    check("... for a week", len([x for x in go(tmp, sec, DAY + timedelta(days=6))[1] if "not read yet" in x]) == 1
          and not [x for x in go(tmp, sec, DAY + timedelta(days=7))[1] if "not read yet" in x])
with started() as (tmp, sec):
    sec.add(12, "N-14", DAY, XX_NOTICE)
    sec.add(13, "497K/A", DAY, XX_NOTICE)
    sec.add(14, "485APOS", DAY, XX_NOTICE)
    check("a form nobody listed and an amendment are read; a routine form is not", len(go(tmp, sec)[1]) == 2)
probe = [cw.base_form(f) for f in ("497", "497K", "485BPOS", "25", "25-NSE", "N-8F", "8-K", "497K/A")]
check("every form the watch exists for is outside ROUTINE", not set(probe) & cw.ROUTINE)

# 6. The cap: at most DOCS_PER_DAY documents a day, hard forms first, the rest later; nothing is lost.
with started() as (tmp, sec):
    sec.add(20, "8-K", DAY - timedelta(days=1), SISTER)
    for i in range(cw.DOCS_PER_DAY + 1):
        sec.add(30 + i, "497", DAY, SISTER)
    n, s, _ = go(tmp, sec)
    check("the cap holds, the hard form comes first, and a note counts what waits",
          len(sec.doc_requests()) == cw.DOCS_PER_DAY and "000020" in sec.doc_requests()[0]
          and any("2 relevant filing(s) still to read" in x for x in n), (len(sec.doc_requests()), n))
    go(tmp, sec, hh=23)
    check("a second run on the same day does not pass the cap", len(sec.doc_requests()) == cw.DOCS_PER_DAY)
    sec.asked.clear()
    n, s, _ = go(tmp, sec, DAY + timedelta(days=1))
    check("the next day reads the rest", len(sec.doc_requests()) == 2 and not any("still to read" in x for x in n), n)

with started() as (tmp, sec):                             # the record day: 40 yearly updates, and a closure notice among them
    sec.add(50, "497", DAY, XX_CLOSURE)
    for i in range(20):
        sec.add(100 + i, "497K", DAY, SISTER)
        sec.add(150 + i, "485BPOS/A", DAY, SISTER)
    n, s, _ = go(tmp, sec)
    check("in a burst of yearly updates the 497 comes first: its closure notice gives a STOP on that day",
          len(s) == 1 and "names XX and speaks of a closure" in s[0] and "000050" in sec.doc_requests()[0], (s, sec.asked[:3]))
    check("... and filings that only wait for their turn are a note, no STOP", any("33 relevant filing(s) still to read" in x
                                                                                   for x in n), n[-1])

with started() as (tmp, sec):
    for i in range(12):
        sec.add(100 + i, "497K", DAY, SISTER)
    sec.add(50, "497", DAY, 404)
    s = go(tmp, sec)[1]
    check("one missing new document (404) speaks for itself alone, not for those that wait", len(s) == 1 and "(1); open it" in s[0]
          and "000050" in s[0], s)

# 7. Blind: never silent. Refusal, network failure, block page, changed format; then the weekly reminder.
changed = b'{"cik": "0001976517", "filings": "moved"}'
for why, feed, words in (("SEC refuses (403)", 403, "http_error 403"), ("the network fails", OSError("no route"), "no route"),
                         ("a block page with status 200", b"<html>Undeclared Automated Tool</html>", "http_error 403"),
                         ("a web page in place of the list", b"<html>hello</html>", "invalid 200"),
                         ("the format changed", b'{"cik"' + changed[6:], "changed its format")):
    with started() as (tmp, sec):
        sec.feed = feed
        n, s, _ = go(tmp, sec)
        check(f"{why}: a note with the reason and the last good list, no STOP",
              not s and len(n) == 1 and words in n[0] and "last good list 2027-02-01" in n[0], (n, s))
        check(f"{why}: only one request, no second try", sec.asked == [cw.FEED_URL], sec.asked)
with started() as (tmp, sec):                             # last good list on Monday 2027-02-01
    sec.feed = 403
    seen = [len(go(tmp, sec, D(2027, 2, 1) + timedelta(days=k))[1]) for k in range(1, 16)]
    check("blind for days: the first STOP comes 7 days after the last good list, then one a week",
          seen == [0] * 6 + [1] + [0] * 6 + [1] + [0], seen)
    n, s, _ = go(tmp, sec, D(2027, 2, 24))                # no run on 02-22, when three weeks were full: the next run reminds
    check("a week that ended while the computer was off still reminds on the next run, and says where to look",
          len(s) == 1 and s[0].startswith("weekly reminder") and cw.BY_HAND in s[0], s)
    sec.feed = None
    n, s, _ = go(tmp, sec, D(2027, 2, 25))
    check("it ends when SEC answers again", (n, s) == ([], []), (n, s))
with tempfile.TemporaryDirectory() as tmp:
    sec = Sec()
    sec.feed = 403
    n, s, _ = go(tmp, sec, D(2027, 2, 1))
    check("refused from the first day: a note", len(n) == 1 and "last good list none" in n[0] and not s)
    check("... and the weekly reminder a week later", len(go(tmp, sec, D(2027, 2, 8))[1]) == 1)
with started() as (tmp, sec):                             # the list arrives, the documents do not
    sec.add(12, "497", DAY, 403)
    sec.add(13, "497", DAY, 403)
    n, s, _ = go(tmp, sec)                                # Tuesday
    check("new filings that SEC refuses: one STOP on that day with their links, and one request only",
          len(sec.doc_requests()) == 1 and len(s) == 1 and s[0].startswith(cw.URGENT) and "(2); open it and look for XX" in s[0]
          and "000013/a.htm" in s[0] and "000012/a.htm" in s[0], (n, s))
    n, s, _ = go(tmp, sec, DAY + timedelta(days=1))
    check("... on the next day a note", not s and any("could not read 2 filing(s)" in x for x in n), (n, s))
    seen = [go(tmp, sec, DAY + timedelta(days=k))[1] for k in range(2, 14)]
    check("... then one reminder, on the first Monday after 7 full days, that names the documents",
          [len(s) for s in seen] == [0] * 11 + [1] and seen[-1][0].startswith("weekly reminder")
          and cw.BY_HAND in seen[-1][0] and "000013/a.htm" in seen[-1][0] and "000012/a.htm" in seen[-1][0], seen)
    sec.docs = {k: XX_CLOSURE for k in sec.docs}
    check("... and when it arrives, XX's news still gives its STOPs", len(go(tmp, sec, D(2027, 2, 17))[1]) == 2)


def year_start(answer, days=60, more=lambda sec, day: None):
    """STOPs per day from Friday 2026-12-25 on, with a backlog of 23 filings that all get `answer`."""
    with tempfile.TemporaryDirectory() as tmp:
        sec = Sec()
        for i in range(23):
            sec.add(1 + i, "497", D(2026, 11, 10) + timedelta(days=i), answer)
        out = {}
        for k in range(days):
            day = D(2026, 12, 25) + timedelta(days=k)
            more(sec, day)
            out[day] = go(tmp, sec, day)[1]
        return out


for why, answer in (("SEC refuses each of 23 documents", 403), ("23 documents hold no text", b"%PDF-1.7")):
    said = [d for d, s in year_start(answer).items() if s]
    check(f"{why}, 60 days: the reminder comes at most once in 7 days, on Mondays, and it comes",
          said[0] == D(2027, 1, 4) and all((b - a).days == 7 for a, b in zip(said, said[1:]))
          and len(said) == (7 if answer == 403 else 4), said)
said = year_start(403, 34, lambda sec, day: sec.add(99, "497", day, 403) if day == D(2027, 1, 27) else None)
check("while SEC refuses, a new filing (Wednesday 2027-01-27) still gives its STOP on that day only",
      [d for d, s in said.items() if any(x.startswith(cw.URGENT) and "(1); open it" in x and "000099" in x for x in s)]
      == [D(2027, 1, 27)], said)
with started() as (tmp, sec):
    sec.add(12, "497", DAY, 403)
    go(tmp, sec)
    go(tmp, sec, D(2027, 2, 13))
    n, s, _ = go(tmp, sec, D(2027, 2, 17))
    check("a reminder that fell due while the computer was off comes with the next run", len(s) == 1, s)
    sec.feed = 403                                        # now the list fails too: its own clock counts, not both
    seen = [len(go(tmp, sec, D(2027, 2, 17) + timedelta(days=k))[1]) for k in range(1, 15)]
    check("list and documents dark together: still one reminder a week", seen == [0] * 6 + [1] + [0] * 6 + [1], seen)
with started() as (tmp, sec):
    sec.add(12, "497", DAY, 403)
    sec.add(13, "497", DAY, 403)
    go(tmp, sec)
    sec.asked.clear()
    go(tmp, sec, DAY + timedelta(days=1))
    check("a filing never asked for comes before one that SEC refused", "000012" in sec.doc_requests()[0], sec.asked)
with started() as (tmp, sec):
    sec.add(12, "497", DAY, 403)
    go(tmp, sec)
    for k, want in ((34, True), (35, False)):
        sec.asked.clear()
        n, s, _ = go(tmp, sec, DAY + timedelta(days=k))
        check(f"a document refused for {k} days: {'asked again, with a note' if want else 'given up, after four reminders'}",
              bool(sec.doc_requests()) == want and any("could not read" in x for x in n) == want, (sec.asked, n))
with started() as (tmp, sec):
    sec.add(12, "497", DAY, 404)
    sec.add(11, "497", DAY, SISTER)
    go(tmp, sec)
    check("one missing document (404) does not stop the others", len(sec.doc_requests()) == 2)
with started() as (tmp, sec):
    sec.add(12, "497", DAY, b"%PDF-1.7 no text")
    s = go(tmp, sec)[1]
    check("a new document without searchable text gives a STOP on that day, then a note, never silence",
          len(s) == 1 and "open it and look for XX" in s[0]
          and any("could not read 1 filing(s)" in x for x in go(tmp, sec, DAY + timedelta(days=1))[0]), s)
    for k, want in ((34, True), (35, False)):
        n = go(tmp, sec, DAY + timedelta(days=k))[0]
        check(f"... {k} days later the note {'is still there' if want else 'has ended'}",
              any("could not read" in x for x in n) == want, n)

# 8. The client: the project's generic agent, no name, no address, no disguise.
check("the User-Agent stays generic: no address, no browser name",
      "@" not in fetch.USER_AGENT and "Mozilla" not in fetch.USER_AGENT and fetch.USER_AGENT.startswith("defined-target-lab"))
source = Path(cw.__file__).read_text(encoding="utf-8")
check("the watch sets no header of its own", "headers=" not in source and "Request(" not in source)

# 8b. docs/CLOSURE.md, which the STOP names, agrees with the frozen rules as the code applies them, and passes the lint.
doc = (ROOT / "docs" / "CLOSURE.md").read_text(encoding="utf-8")
EVENT, REVIEWS_OVER = D(2026, 11, 2), D(2030, 1, 11)


def words_after_event():
    """The verdict script's word for each hypothesis on empty data with one closure: 'void' if the event touches it."""
    import pandas as pd
    from definedtarget import verdicts as v
    empty = v.Inputs(state=pd.DataFrame({k: [] for k in ("as_of", "shares_outstanding", "contracts", "contracts_per_share",
                                                          "cash_weight", "nav_published", "market_price", "flow_day",
                                                          "day_after_flow", "strike", "expiry")}),
                     model=pd.DataFrame(), prices={}, dividends=[(D(2026, 12, 18), 1.0)], voids=[(EVENT, "fund closed")])
    with mock.patch.object(v, "h1_stat", lambda inp: ([], [])), mock.patch.object(v, "h9_stat", lambda inp: ([], [])):
        return {r.id: r.status for r in v.all_results(REVIEWS_OVER, lambda cutoff: empty)}      # no creation events


words = words_after_event()
voided = {h for h, w in words.items() if w == "void"}
check("CLOSURE.md: H1 to H19 except H7 and H7a go void, as the verdict script does it",
      "H1 to H19, except H7 and H7a" in doc and voided == {f"H{i}" for i in range(1, 20)} - {"H7"}
      and not {"H7", "H7a"} & voided, words)
from definedtarget import ledger  # noqa: E402

frozen = {e["id"] for e in ledger.read() if e["kind"] == "hypothesis"}
check("CLOSURE.md: every other frozen hypothesis is on the list that continues",
      frozen - voided == {"H7", "H7a", "H20", "H21"} and "**These continue:** H7, H7a, H20 and H21." in doc, frozen - voided)
p1 = next(e for e in ledger.read() if e["id"] == "P1")
fc1 = next(e for e in ledger.read() if e["id"] == "FC1")
void_rule = next(r for r in p1["rules"] if r.startswith("Void events"))
rule8 = next(r for r in fc1["rules"] if "Void months" in r)
check("the frozen words that CLOSURE.md rests on are unchanged",
      all(w in void_rule for w in ("closes, liquidates", "a roll", "reverse-splits before a review date"))
      and "announces" not in void_rule and "distribution" not in void_rule
      and all(w in rule8 for w in ("splits, reverse splits, pays a distribution, rolls, announces closure", "never published",
                                   "A creation or redemption is not a void")))
from definedtarget import verdicts  # noqa: E402
from definedtarget.forward import forecast  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    month = {"origin": "2027-03-31", "target": "2027-04-30", "seed": 202703, "paths": 1, "models": {}}
    raises("CLOSURE.md: the code still refuses the void entry that rule 8 asks for (when this fails, update the page)",
           lambda: forecast.append_log(forecast.outcome_entry(month, void="NAV(t) never published"), Path(tmp) / "log.jsonl",
                                       now=datetime(2027, 5, 3, tzinfo=timezone.utc)), "no forecast for 2027-03-31")
check("CLOSURE.md says that rule 8 asks for those entries and that the code cannot write them yet",
      "Rule 8 asks for an outcome entry" in doc and "The code cannot write these entries yet" in doc
      and all(w in rule8 for w in ('the outcome entry records "void" and the reason', "NAV(t) or NAV(T) is never published"))
      and any("Every origin counts" in r for r in fc1["rules"]))
check("CLOSURE.md and the STOP name the same funds for H5, and H12's minimum is the script's",
      set(re.findall(r"[A-Z]{4}", cw.SPY_CALL_FUNDS)) == {"TPAY", "XDTE", "XPAY"} and doc.count("TPAY, XDTE and XPAY") == 2
      and f"minimum of {verdicts.MIN_SAMPLE['H12']} closes" in doc)
spans = set(re.findall(r"`([^`]+)`", doc))
files = {re.sub(r"^py -I ", "", s).split()[0].replace("\\", "/") for s in spans if "/" in s or "\\" in s}
absent = {f for f in files if not f.startswith("data/") and not (ROOT / f).exists()}
check(f"CLOSURE.md names only files that exist ({len(files)})", len(files) > 6 and not absent, absent)
spec = importlib.util.spec_from_file_location("ste_check", ROOT / "scripts" / "ste_check.py")
ste = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ste)
check("CLOSURE.md passes the ASD-STE100 lint", ste.check_file(ROOT / "docs" / "CLOSURE.md") == [],
      ste.check_file(ROOT / "docs" / "CLOSURE.md"))

# 9. The routine passes notes and STOPs on; without a capture it asks SEC nothing.
with started() as (tmp, sec):
    sec.add(12, "497", DAY, XX_CLOSURE)
    go(tmp, sec)
    now = datetime(2027, 2, 2, 23, 0, tzinfo=timezone.utc)
    with mock.patch.object(fetch.urllib.request, "urlopen", side_effect=AssertionError("network used")):
        note, stops = routine.run(root=tmp, report_dir=tmp / "out", now=now, capture=False)
    check("routine.run returns the closure STOP first", stops and "names XX and speaks of a closure" in stops[0], stops)
    check("routine.run prints the watch's notes", any("new SEC filing(s)" in x for x in note), note)
    failed = [{"source": "roundhill", "name": "dailynav.csv", "result": "http_error", "status": 500}]
    with mock.patch.object(routine.roundhill, "capture_all", return_value=failed), \
            mock.patch.object(routine.external, "capture_all", return_value=[]), \
            mock.patch.object(cw, "capture_all", return_value=[]):
        note, stops = routine.run(root=tmp, report_dir=tmp / "out", now=now)
    check("a closure STOP comes before every other STOP (a notification shows only the first words)",
          "names XX" in stops[0] and "latest-day file failed" in stops[1], stops)
    with mock.patch.object(cw, "report", side_effect=RuntimeError("boom")):
        note, stops = routine.run(root=tmp, report_dir=tmp / "out", now=now, capture=False)
    check("a watch that crashes gives a STOP with the link to check by hand",
          any("closure watch failed (RuntimeError: boom)" in x and cw.BY_HAND in x for x in stops), stops)
with started() as (tmp, sec):
    sec.add(12, "497", DAY, SISTER_CLOSURE)
    go(tmp, sec)
    with mock.patch.object(routine.roundhill, "capture_all", return_value=failed), \
            mock.patch.object(routine.external, "capture_all", return_value=[]), \
            mock.patch.object(cw, "capture_all", return_value=[]):
        note, stops = routine.run(root=tmp, report_dir=tmp / "out", now=now)
    check("the closure of another fund comes after the STOPs about XX and its data",
          "latest-day file failed" in stops[0] and "closure of other funds" in stops[-1], stops)
    check("previous_run: the last run on an earlier UTC day, and None before the first",
          cw.previous_run(tmp, now) == datetime(2027, 2, 1, 22, 10, tzinfo=timezone.utc)
          and cw.previous_run(tmp, now - timedelta(days=1)) is None, cw.previous_run(tmp, now))
with tempfile.TemporaryDirectory() as tmp:
    note, stops = routine.run(root=tmp, report_dir=Path(tmp) / "out", now=now, capture=False)
    check("a data folder where the watch never ran stays silent about it", not any("SEC" in x or "watch" in x
                                                                                   for x in note + stops), (note, stops))


# 10. Mutations: each boundary moved by one step changes one of the cases above.
def closure_after(k):
    with started() as (tmp, sec):
        sec.add(12, "497", DAY, XX_CLOSURE)
        go(tmp, sec)
        return len(go(tmp, sec, DAY + timedelta(days=k))[1])


def old_sister(back):
    with started() as (tmp, sec):
        sec.add(12, "497", DAY - timedelta(days=back), SISTER_CLOSURE)
        return len(go(tmp, sec)[1])


def blind_after(k):
    with started() as (tmp, sec):                         # the last good list is one day before DAY
        sec.feed = 403
        return len(go(tmp, sec, DAY + timedelta(days=k - 1))[1])


def list_again(hours):
    """Requests for the list by a second run `hours` after one at 02:00 UTC."""
    with started() as (tmp, sec):
        for h in (2, 2 + hours):
            cw.check(tmp, datetime(2027, 2, 2, h, 0, tzinfo=timezone.utc), getter=sec, sleep=lambda: None)
        return sec.asked.count(cw.FEED_URL)


def document_reminder(k):
    """A reminder on Monday 2027-02-15 for a document first refused k days before?"""
    with started(D(2027, 1, 20)) as (tmp, sec):
        first = D(2027, 2, 15) - timedelta(days=k)
        sec.add(12, "497", first, 403)
        go(tmp, sec, first)
        go(tmp, sec, D(2027, 2, 14))
        return len(go(tmp, sec, D(2027, 2, 15))[1])


def documents(back):
    with tempfile.TemporaryDirectory() as tmp:
        sec = Sec([filing(1, "497", DAY - timedelta(days=back))])
        go(tmp, sec)
        return len(sec.doc_requests())


def capped():
    with started() as (tmp, sec):
        for i in range(9):
            sec.add(30 + i, "497", DAY, SISTER)
        go(tmp, sec)
        return len(sec.doc_requests())


def unreadable_after(k):
    with started() as (tmp, sec):
        sec.add(12, "497", DAY, b"%PDF")
        go(tmp, sec)
        return sum("could not read" in x for x in go(tmp, sec, DAY + timedelta(days=k))[0])


def size(n):
    return cw.classify(b"Roundhill plan of liquidation ".ljust(n, b"x"))[1]


for name, value, probe, right in (
        ("REPEAT_DAYS", 6, lambda: closure_after(6), 1), ("REPEAT_DAYS", 8, lambda: closure_after(7), 0),
        ("FRESH_DAYS", 13, lambda: old_sister(14), 1), ("FRESH_DAYS", 15, lambda: old_sister(15), 0),
        ("BLIND_DAYS", 6, lambda: blind_after(6), 0), ("BLIND_DAYS", 8, lambda: blind_after(7), 1),
        ("BLIND_DAYS", 6, lambda: document_reminder(6), 0), ("BLIND_DAYS", 8, lambda: document_reminder(7), 1),
        ("LIST_HOURS", 11, lambda: list_again(11), 1), ("LIST_HOURS", 13, lambda: list_again(12), 2),
        ("LOOKBACK_DAYS", 89, lambda: documents(90), 1), ("LOOKBACK_DAYS", 91, lambda: documents(91), 0),
        ("DOCS_PER_DAY", 7, capped, 8), ("DOCS_PER_DAY", 9, capped, 8),
        ("GIVE_UP_DAYS", 34, lambda: unreadable_after(34), 1), ("GIVE_UP_DAYS", 36, lambda: unreadable_after(35), 0),
        ("SHORT", 29_999, lambda: size(30_000), "liquidation"), ("SHORT", 30_001, lambda: size(30_001), None),
        ("LAUNCH", cw.LAUNCH + timedelta(days=1), lambda: cw.to_read([{**filing(1, "497", LAUNCH),
                                                                      "filingDate": LAUNCH}], LAUNCH) != [], True)):
    before = probe()
    with mock.patch.object(cw, name, value):
        after = probe()
    check(f"mutation: {name} = {value} changes its case", before == right and after != right, (before, after))
