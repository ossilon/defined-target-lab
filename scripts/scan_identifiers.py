#!/usr/bin/env python3
"""Refuse to publish personal identifiers, secrets or data files.  Run before every push:

    py -I scripts\\scan_identifiers.py          (must print "0 problem(s)")

It checks every file that git would publish (everything .gitignore does not exclude, matched the way git matches):
1. personal terms from the PRIVATE list identifiers_local.txt (git-ignored, so the list itself is never published),
   in file contents and file names. The author's public handle may appear only where attribution needs it: the
   LICENSE copyright line, the CITATION.cff author line, the README citation line, the repository URL, and the
   simulator's GitHub Pages address in the README and web/index.html. The scan reads the handle and the URL from
   CITATION.cff, so this code never names them;
2. generic leaks: Windows/Unix home-directory paths, email addresses, things that look like API keys or tokens,
   plus British spellings (the public style rule is plain American English);
3. data files that must never be published (CSV/JSON/JSONL/XLS/PDF/Parquet outside the fund specs and docs). The
   run manifests, the golden files and two logs pass, but only with the shape that the project's tools write; image
   files outside docs/img/ (a screenshot can carry licensed data), and text files with 5 or more dated numeric rows
   (a daily series pasted into a document).

tests/test_license_guard.py runs the same scan, so the test suite fails before any data can reach a push.
"""
import functools
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".py", ".md", ".txt", ".json", ".toml", ".cfg", ".ini", ".yml", ".yaml", ".html", ".js", ".css",
                 ".csv", ".gitignore", ".cff", ".svg", ""}
GENERIC = {
    # one or two backslashes: JSON doubles every backslash in a Windows path (found 2026-10-18)
    "home directory path": re.compile(r"[A-Za-z]:\\{1,2}Users\\{1,2}[^\\\s]+|/home/[a-z0-9_-]+|/Users/[A-Za-z0-9_-]+"),
    "email address": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "possible secret": re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{8,}"),
    # public style rule: plain American English (catches common British spellings). "analyses" passes: it is also
    # the American plural of the noun "analysis" (found 2026-10-18 in frozen protocol FC1); the verb forms analyse,
    # analysed, analysing and analyser still fail.
    "British spelling": re.compile(r"(?i)\b\w*(behaviour|licence|organis|recognis|summaris|centre|neighbour|favour"
                                   r"|colour|programme|labell|modell|cancell|catalogue|whilst|towards|realis|vectoris"
                                   r"|itemis|minimis|maximis|optimis|prioritis|parallelis"
                                   r"|analys(?:e\b|ed|ing|er))\w*"),
}
ALLOWED_EMAILS = {"info@roundhillinvestments.com"}         # public issuer contact, cited in docs
SPELLING_LISTS = {"scripts/scan_identifiers.py", "scripts/ste_check.py"}   # they list the British spellings to catch
DATA_SUFFIXES = {".csv", ".json", ".jsonl", ".xls", ".xlsx", ".pdf", ".parquet"}
ALLOWED_DATA_DIRS = ("definedtarget/funds/", "docs/")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
ALLOWED_IMAGE_DIRS = ("docs/img/",)
# The frozen prediction ledger and the forecast-check log (FC1) must be public (they prove pre-registration). They
# hold text only (the log: dates, fingerprints and PITs); the scan still checks their contents like any text file.
ALLOWED_DATA_FILES = {"forward/predictions.jsonl", "forward/forecast_log.jsonl"}
# Run manifests (montecarlo.manifest): fingerprints, settings and versions, no data; contents scanned too.
ALLOWED_MANIFEST_DIR = "results/manifests/"
# Golden files (scripts/golden_vol.py): the published aggregates of the findings. Only these file names pass, each with
# its own kind, and golden_problems() refuses a file that could hold a daily series.
GOLDEN_NAME = {re.compile(r"results/golden/F\d{1,3}\.json"): "golden aggregates",
               re.compile(r"results/golden/audit_v\d{3}\.json"): "audit aggregates"}
GOLDEN_KEYS = {"golden aggregates": {"finding", "kind", "manifests", "numbers", "output_sha256", "study", "tables",
                                     "verdict"},
               "audit aggregates": {"kind", "numbers", "source_sha256", "tables"}}
GOLDEN_ROWS, GOLDEN_IN_ROW, GOLDEN_NAMES = 20, 12, 60     # most rows in a table, numbers in a row, named numbers
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATE = re.compile(r"(?<!\d)(?:19|20)\d\d([-/. _]?)(?:0[1-9]|1[0-2])\1(?:0[1-9]|[12]\d|3[01])(?!\d)"      # 2026-10-13
                  r"|(?<!\d)\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)?\d\d(?!\d)"                               # 10/13/2026
                  r"|(?<!\d)(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!\d)"                             # 10-13
                  rf"|\b{_MONTH}\.? \d{{1,2}}\b(?!\d)|\b\d{{1,2}}[ -]{_MONTH}\b", re.IGNORECASE)         # Oct 13, 13 Oct
# A clock time in a run manifest shows when the author worked. Only the end or the start of a day may stand there.
CLOCK = re.compile(r"\d\d\d\d-\d\d-\d\d[T ](?!23:59:59|00:00:00)\d\d:\d\d")
# The allowed JSON must have the shape these tools write, so a private forecast or a pasted price series cannot pass
# as a manifest or a log line (audit of v0.3.0, D12).
MANIFEST_KEYS = {"kind", "name", "argv", "seeds", "settings", "deterministic", "inputs", "code", "date_utc", "seconds",
                 "versions", "output"}
FORECAST_LOG_KEYS = {"kind", "protocol", "origin", "target", "seed", "paths", "models", "forecast_sha256",
                     "code_sha256", "pit", "void", "events_review", "outcomes", "voids", "summary",
                     "recorded_utc_date", "late", "prev_hash", "row_hash"}


def golden_kind(rel):
    """The kind a golden file with this name must have, or None if the name is not allowed."""
    return next((kind for rx, kind in GOLDEN_NAME.items() if rx.fullmatch(rel)), None)


def golden_problems(rel, rec):
    """Why this golden file must not be published: another kind, unknown keys, text, a date, or a list or table long
    enough to be a series. Its numbers are in "tables" {table: {row: [numbers]}} and "numbers" {name: number or list}."""
    kind = golden_kind(rel)
    if not isinstance(rec, dict) or rec.get("kind") != kind or set(rec) - GOLDEN_KEYS[kind]:
        return [f"{rel}: not a golden file ({kind}): unexpected kind or fields"]
    tables, named = rec.get("tables"), rec.get("numbers")
    if not isinstance(tables, dict) or not isinstance(named, dict) or not all(isinstance(t, dict) for t in tables.values()):
        return [f"{rel}: 'tables' or 'numbers' does not have the shape of a golden file"]
    out = []

    def value(where, v):
        for x in v if isinstance(v, list) else [v]:
            if type(x) not in (int, float) or x != x or abs(x) == float("inf"):
                out.append(f"{rel}: {where} holds something that is not a number")
            elif DATE.search(f"{x:.0f}") and float(x).is_integer():
                out.append(f"{rel}: {where} holds a number that reads as a date")
        if isinstance(v, list) and len(v) > GOLDEN_IN_ROW:
            out.append(f"{rel}: {where} holds {len(v)} numbers; at most {GOLDEN_IN_ROW}, a longer list can be a series")

    for table, body in tables.items():
        if len(body) > GOLDEN_ROWS:
            out.append(f"{rel}: the table {table!r} has {len(body)} rows; at most {GOLDEN_ROWS}")
        for row, v in body.items():
            value(f"{table} / {row}", v)
    if len(named) > GOLDEN_NAMES:
        out.append(f"{rel}: {len(named)} named numbers; at most {GOLDEN_NAMES}")
    for name, v in named.items():
        value(name, v)
    out += [f"{rel}: the key {k!r} holds a date; a golden file holds aggregates only"
            for k in (*tables, *named, *(r for t in tables.values() for r in t)) if DATE.search(k)]
    fixed = {"finding": r"F\d{1,3}", "study": r"\w+", "verdict": r"PASS|MISS", "output_sha256": r"[0-9a-f]{64}",
             "source_sha256": r"[0-9a-f]{64}"}
    out += [f"{rel}: {k} is not what the tool writes" for k, rx in fixed.items()
            if k in rec and not (isinstance(rec[k], str) and re.fullmatch(rx, rec[k]))]
    names = rec.get("manifests", [])
    if not (isinstance(names, list) and all(isinstance(n, str) and re.fullmatch(r"\w+_\d{4}-\d\d-\d\d_[0-9a-f]{10}\.json", n)
                                            for n in names)):
        out.append(f"{rel}: 'manifests' is not a list of run manifest names")
    return out


def json_shape_problems(rel, text):
    """Problems with an allowed JSON file whose shape is not what the project's tools write."""
    import json
    try:
        if rel.endswith(".jsonl"):
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
            if rel == "forward/predictions.jsonl":
                return []                                    # the frozen ledger: checked by tests/test_ledger.py
            # FC2 (the draft dynamics-model protocol, v0.3.1 step 6) appends its own report entries to the same log
            bad = [i for i, r in enumerate(rows, 1) if not isinstance(r, dict) or r.get("protocol") not in ("FC1", "FC2")
                   or r.get("kind") not in ("forecast", "outcome", "report") or set(r) - FORECAST_LOG_KEYS]
            return [f"{rel}:{i}: not a forecast-log entry (unexpected kind or fields)" for i in bad]
        rec = json.loads(text)
    except ValueError:
        return [f"{rel}: not valid JSON"]
    if golden_kind(rel):
        return golden_problems(rel, rec)
    if CLOCK.search(text):
        return [f"{rel}: a clock time ({CLOCK.search(text).group(0)}); publish the date or the end of the day only"]
    ok = (isinstance(rec, dict) and rec.get("kind") == "run manifest" and not set(rec) - MANIFEST_KEYS
          and all(isinstance(v, dict) and set(v) <= {"file", "bytes", "sha256"} for v in rec.get("inputs", {}).values()))
    return [] if ok else [f"{rel}: not a run manifest (unexpected kind or fields)"]
# Attribution: where the handle may stand, per file (the handle must follow this prefix directly).
ATTRIBUTION_PREFIX = {"LICENSE": r"^Copyright \(c\) \d{4} ",
                      "CITATION.cff": r"^\s*-\s*(?:name|alias):\s*\"?",
                      "README.md": r"^> "}
URL_FILES = {"CITATION.cff", "README.md"}                 # files that may carry the repository URL
# Files that may carry the simulator's public address (GitHub Pages: https://<owner>.github.io/<repo>/...), which the
# scan works out from the repository URL: the README links to it, and the page's preview tags need absolute links.
PAGES_FILES = {"README.md", "web/index.html"}


def pages_prefix(url):
    """https://github.com/<owner>/<repo> -> https://<owner>.github.io/<repo>/ (GitHub Pages lower-cases the owner)."""
    m = re.match(r"https://github\.com/([^/\s]+)/([^/\s]+?)/?$", url or "")
    return f"https://{m[1].lower()}.github.io/{m[2]}/" if m else None


def attribution(repo=REPO):
    """(handle, repository URL) from CITATION.cff; (None, None) if the file is missing."""
    path = Path(repo) / "CITATION.cff"
    if not path.exists():
        return None, None
    text = path.read_text(encoding="utf-8")
    h = re.search(r"^\s*-\s*(?:name|alias):\s*\"?([^\"\n]+?)\"?\s*$", text, re.MULTILINE)
    u = re.search(r"^repository-code:\s*\"?([^\"\n]+?)\"?\s*$", text, re.MULTILINE)
    return (h.group(1) if h else None), (u.group(1) if u else None)


def without_attribution(rel, line, handle, url):
    """The line with only the permitted attribution removed, so a personal term anywhere else still counts."""
    if url and rel in URL_FILES:
        line = line.replace(url, "")
    pages = pages_prefix(url)
    if pages and rel in PAGES_FILES:
        line = re.sub(re.escape(pages) + r"[^\s\"'<>)\]]*", "", line)
    if handle and rel in ATTRIBUTION_PREFIX:
        line = re.sub(f"({ATTRIBUTION_PREFIX[rel]}){re.escape(handle)}", r"\1", line)
    return line


def ignore_patterns():
    pats = []
    for line in (REPO / ".gitignore").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            pats.append(line)
    return pats


@functools.lru_cache(maxsize=None)
def _rule(pattern):
    """(regex, negated, directory_only) for one .gitignore line, following gitignore(5).

    A slash at the start or in the middle anchors the pattern to the repository root; otherwise it matches at any
    depth. A trailing slash matches directories only. '*' and '?' never cross a '/'; '**' does.
    """
    negated = pattern.startswith("!")
    pat = pattern[1:] if negated else pattern
    dir_only = pat.endswith("/")
    pat = pat.rstrip("/")
    anchored = "/" in pat
    pat = pat.lstrip("/")
    out, i = "", 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pat.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pat[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pat[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pat[i]), i + 1
    return re.compile(("" if anchored else "(?:.*/)?") + out + r"\Z"), negated, dir_only


def ignored(rel, pats):
    """True if git would ignore the file at `rel` (a path relative to the repository, with '/').

    Like git: each parent folder is checked first, and a file inside an ignored folder stays ignored even if a later
    '!' pattern names it. For the file itself, the last matching pattern wins.
    """
    rules = [_rule(p) for p in pats]
    parts = rel.split("/")
    for depth in range(1, len(parts) + 1):
        sub, is_dir = "/".join(parts[:depth]), depth < len(parts)
        state = None
        for rx, negated, dir_only in rules:
            if dir_only and not is_dir:
                continue
            if rx.match(sub):
                state = not negated
        if is_dir and state:
            return True
        if not is_dir:
            return bool(state)
    return False


def published_files():
    pats = ignore_patterns()
    out = []
    for path in sorted(REPO.rglob("*")):
        if path.is_dir() or ".git" in path.relative_to(REPO).parts:
            continue
        rel = path.relative_to(REPO).as_posix()
        if not ignored(rel, pats):
            out.append((rel, path))
    return out


# A dated row: a line whose first field is an ISO date, followed by at least two decimal numbers. Several such rows in
# one file look like a daily price or NAV series, which the data licenses forbid publishing.
DATED_ROW = re.compile(r"^\s*\|?\s*(19|20)\d\d-\d\d-\d\d\s*[|,;\t]")
DECIMAL = re.compile(r"-?\d+\.\d+")
MAX_DATED_ROWS = 4


def daily_series_rows(text):
    """Number of lines in `text` that look like rows of a dated numeric series."""
    return sum(1 for line in text.splitlines() if DATED_ROW.match(line) and len(DECIMAL.findall(line)) >= 2)


def personal_terms():
    local = REPO / "identifiers_local.txt"
    if not local.exists():
        return None
    out = []
    for line in local.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(re.compile(line, re.IGNORECASE))
    return out


def scan(files=None, personal=(), handle=None, url=None):
    """Problems (list of strings) in the files git would publish: data files, images, daily series, personal terms
    and leaks. `handle` and `url` default to the ones in CITATION.cff."""
    files = published_files() if files is None else files
    if handle is None and url is None:
        handle, url = attribution()
    problems = []
    for rel, path in files:
        for rx in personal:
            if rx.search(rel):
                problems.append(f"{rel}: personal term /{rx.pattern}/ in the file name")
        suffix = path.suffix.lower()
        allowed_file = rel in ALLOWED_DATA_FILES or golden_kind(rel) or (
            rel.startswith(ALLOWED_MANIFEST_DIR) and suffix == ".json")
        if suffix in DATA_SUFFIXES and not rel.startswith(ALLOWED_DATA_DIRS) and not allowed_file:
            problems.append(f"{rel}: data file; git would publish it")
            continue
        if suffix in IMAGE_SUFFIXES and not rel.startswith(ALLOWED_IMAGE_DIRS):
            problems.append(f"{rel}: image file; publish only images this code generates, under docs/img/")
            continue
        if suffix not in TEXT_SUFFIXES and not allowed_file:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if allowed_file:
            problems += json_shape_problems(rel, text)
        rows = daily_series_rows(text)
        if rows > MAX_DATED_ROWS:
            problems.append(f"{rel}: {rows} dated numeric rows; looks like a daily series")
        for n, line in enumerate(text.splitlines(), 1):
            checked = without_attribution(rel, line, handle, url)
            for rx in personal:
                if rx.search(checked):
                    problems.append(f"{rel}:{n}: personal term /{rx.pattern}/")
            for name, rx in GENERIC.items():
                if name == "British spelling" and rel in SPELLING_LISTS:
                    continue                                   # these files list the spellings they look for
                for m in rx.finditer(line):
                    if name == "email address" and m.group(0).lower() in ALLOWED_EMAILS:
                        continue
                    problems.append(f"{rel}:{n}: {name}: {m.group(0)[:40]}")
    return problems


def main():
    personal = personal_terms()
    if personal is None:
        print("WARNING: identifiers_local.txt not found; only generic checks run")
        personal = []
    files = published_files()
    problems = scan(files, personal)
    for p in problems:
        print(p)
    print(f"\nscanned {len(files)} publishable files; {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
