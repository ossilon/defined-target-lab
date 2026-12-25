"""Importing cloud captures (a clone of the private capture repository) into the local data folder.

Synthetic files only. Checks: files copied once with their manifest records; a different local copy is kept, not
overwritten; an altered cloud file is refused; "latest" follows download time even when imports arrive out of order;
TradingView replies are filed through listed.store with the read time from the file name; one bad reply or a locked table
never costs a later close, and the command says how many quotes it filed.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tempfile
from pathlib import Path

from _harness import check

from definedtarget.forward import cloud_import, fetch, listed, parse, strips


def put(root, rel, body):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    return {"sha256": hashlib.sha256(body).hexdigest(), "path": rel, "bytes": len(body)}


def manifest(root, recs):
    p = Path(root) / "raw" / "manifest.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")


with tempfile.TemporaryDirectory() as tmp:
    clone, local = Path(tmp) / "research-captures", Path(tmp) / "data"
    (clone / ".git").mkdir(parents=True)
    cloud = clone / "roundhill"
    a = put(cloud, "raw/roundhill/2026-10-17/dailynav.csv", b"Fund Name,Fund Ticker,CUSIP,Net Assets\ncloud,XX\n")
    b = put(cloud, "raw/roundhill/2026-10-17/xx_daily.csv", b"cloud version\n")
    c = put(cloud, "raw/roundhill/2026-10-17/bidask_xx.json", b"{}")
    recs = [
        {"url": "u/dailynav", "name": "dailynav.csv", "source": "roundhill", "fetched_utc": "2026-10-17T04:00:00Z",
         "result": "saved", **a},
        {"url": "u/xx_daily", "name": "xx_daily.csv", "source": "roundhill", "fetched_utc": "2026-10-17T03:00:00Z",
         "result": "saved", **b},
        {"url": "u/bidask", "name": "bidask_xx.json", "source": "roundhill", "fetched_utc": "2026-10-17T04:00:00Z",
         "result": "saved", **c},
        {"url": "u/x", "name": "x.csv", "source": "roundhill", "fetched_utc": "2026-10-17T04:00:00Z",
         "result": "network_error"},
    ]
    (cloud / c["path"]).write_bytes(b"{tampered}")              # the file no longer matches its fingerprint
    manifest(cloud, recs)
    # Local: a newer, different xx_daily.csv already saved under the same path.
    d = put(local, "raw/roundhill/2026-10-17/xx_daily.csv", b"local newer version\n")
    manifest(local, [{"url": "u/xx_daily", "name": "xx_daily.csv", "source": "roundhill",
                      "fetched_utc": "2026-10-17T05:00:00Z", "result": "saved", **d}])

    n = cloud_import.import_files(clone, root=local)
    check("saved cloud files are imported; an altered one is refused; errors are skipped",
          n == {"imported": 2, "already": 0, "refused": 1}, n)
    check("a cloud file lands at the same path", (local / a["path"]).read_bytes().startswith(b"Fund Name"))
    check("a different local copy is kept, and the cloud copy sits beside it",
          (local / d["path"]).read_bytes() == b"local newer version\n"
          and (local / "raw/roundhill/2026-10-17/xx_daily__cloud.csv").read_bytes() == b"cloud version\n")
    check("imported records are marked as coming from the cloud",
          sum(1 for r in fetch.read_manifest(local) if r.get("via") == "cloud") == 2)
    latest = parse.saved_versions(local, "xx_daily")[-1]
    check("'latest' is the most recent download, even though the cloud record was appended later",
          latest["fetched_utc"] == "2026-10-17T05:00:00Z", latest)
    with parse.captured_by("2026-10-17T04:30:00Z"):
        cut = parse.saved_versions(local, "xx_daily")
    check("captured_by() hides files downloaded after the cutoff (P2: data captured by the review date)",
          [r["fetched_utc"] for r in cut] == ["2026-10-17T03:00:00Z"], cut)
    check("outside captured_by() every saved version is visible again", len(parse.saved_versions(local, "xx_daily")) == 2)
    again = cloud_import.import_files(clone, root=local)
    check("a second import copies nothing", again == {"imported": 0, "already": 2, "refused": 1}, again)

    # TradingView replies: filed through listed.store with the file name's read time.
    reply = json.dumps({"success": True, "data": {listed.option_symbol(10000): {"bid": 530.0, "ask": 590.0},
                                                  "SP:SPX": {"close": 7800.0}, "AMEX:SPY": {"close": 777.0}}})
    qdir = clone / "tradingview" / "spx_dec2029_calls"
    qdir.mkdir(parents=True)
    (qdir / "20261016T213356Z.json").write_text(reply, encoding="utf-8")   # Fri 17:33 New York: inside
    q = cloud_import.import_quotes(clone, root=local)
    check("a cloud reply is filed with its own read time and P2's window check",
          len(q) == 1 and str(q[0]["close"]) == "2026-10-16" and q[0]["in_window"], q)
    check("importing the same reply again files nothing new", cloud_import.import_quotes(clone, root=local) == [])

# Audit of v0.3.1, S5-4 and S5-5: one bad reply never stops the later closes, and a locked table loses none. S5-1: the
# import says how many option quotes it filed. Five sessions (17:33 New York, inside the window), the middle three bad.
CALL = listed.option_symbol(10000)
GOOD = json.dumps({"success": True, "data": {CALL: {"bid": 530.0, "ask": 590.0}, "SP:SPX": {"close": 7800.0},
                                             "AMEX:SPY": {"close": 777.0}}})
NO_QUOTE = json.dumps({"success": True, "data": {"SP:SPX": {"close": 7800.0}, "AMEX:SPY": {"close": 777.0}},
                       "missing": [CALL]})
BAD = {"20261019T213356Z": '{"success": true, "data": {"SP:SPX": {"last": 7800.0}}}',             # no close at all
       "20261020T213356Z": '{"success": true, "data": {"' + CALL + '": {"bid": "n/a", "ask": {}}}}',  # a price that is none
       "20261021T213356Z": '{"success": true, "data": {"' + CALL + '": [530.0, 590.0], "SP:SPX": 7800.0}}'}   # no row
spec = importlib.util.spec_from_file_location("import_captures_cli",
                                              Path(cloud_import.__file__).parents[2] / "scripts" / "import_captures.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def run_import(clone, local):
    """(exit code, printed lines) of the import command on a made-up clone and data folder."""
    old, out = os.environ.get("DEFINEDTARGET_DATA"), io.StringIO()
    os.environ["DEFINEDTARGET_DATA"] = str(local)
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([str(clone)])
    finally:
        if old is None:
            del os.environ["DEFINEDTARGET_DATA"]
        else:
            os.environ["DEFINEDTARGET_DATA"] = old
    return code, out.getvalue().splitlines()


for sub, module, imports in (("spx_dec2029_calls", listed, cloud_import.import_quotes),
                             ("spx_strips", strips, cloud_import.import_strips)):
    with tempfile.TemporaryDirectory() as tmp:
        clone, local = Path(tmp) / "research-captures", Path(tmp) / "data"
        qdir = clone / "tradingview" / sub
        qdir.mkdir(parents=True)
        for name, text in {"20261016T213356Z": GOOD, **BAD, "20261022T213356Z": GOOD}.items():
            (qdir / f"{name}.json").write_text(text, encoding="utf-8")
        got = imports(clone, root=local)
        refused = {x["file"]: x["refused"] for x in got if "refused" in x}
        check(f"{sub}: malformed replies are refused one by one, with the reason; the closes before and after are filed",
              set(refused) <= {f"{n}.json" for n in BAD} and "20261021T213356Z.json" in refused and all(refused.values())
              and {"2026-10-16", "2026-10-22"} <= {r["close_date"] for r in module.load(local)}, got)
        table = local / "tables" / ("listed_chain.csv" if module is listed else "listed_strips.csv")
        for f in qdir.glob("*.json"):
            f.unlink()
        for name in ("20261023T213356Z", "20261026T213356Z"):
            (qdir / f"{name}.json").write_text(GOOD, encoding="utf-8")
        rows = table.read_bytes()
        table.unlink()
        table.mkdir()                                            # the table cannot be opened, as when Excel holds it
        locked = imports(clone, root=local)
        table.rmdir()
        table.write_bytes(rows)
        check(f"{sub}: a locked table is reported for each reply, with what to do",
              len(locked) == 2 and all("not filed" in x["refused"] and "import again" in x["refused"] for x in locked), locked)
        healed = imports(clone, root=local)
        check("... and the next import files both closes",
              [str(x.get("close")) for x in healed] == ["2026-10-23", "2026-10-26"]
              and {"2026-10-23", "2026-10-26"} <= {r["close_date"] for r in module.load(local)}, healed)
        check("... once", imports(clone, root=local) == [])

with tempfile.TemporaryDirectory() as tmp:
    clone, local = Path(tmp) / "research-captures", Path(tmp) / "data"
    (clone / ".git").mkdir(parents=True)
    for sub in ("spx_dec2029_calls", "spx_strips"):
        (clone / "tradingview" / sub).mkdir(parents=True)
    (clone / "roundhill" / "raw").mkdir(parents=True)
    (clone / "roundhill" / "raw" / "manifest.jsonl").write_text("", encoding="utf-8")
    chain, grid = clone / "tradingview" / "spx_dec2029_calls", clone / "tradingview" / "spx_strips"
    for name in ("20261016T213356Z", "20261019T213356Z"):
        (chain / f"{name}.json").write_text(GOOD, encoding="utf-8")
    code, lines = run_import(clone, local)
    check("S5-1: the import says how many option quotes it filed", code == 0 and lines[-1] ==
          "option quotes filed now: 2 (Dec-2029 calls 2 from 2 new replies, strike grid 0 from 0 new replies)", lines)
    (chain / "20261222T213356Z.json").write_text(NO_QUOTE, encoding="utf-8")
    (grid / "20261222T213356Z.json").write_text(NO_QUOTE, encoding="utf-8")
    code, lines = run_import(clone, local)
    check("... and warns when the newest close got none, by name and date (a successful reply can be empty)",
          code == 0 and lines[-1].startswith("option quotes filed now: 0 (") and lines[-1].endswith(
              "; WARNING: NO quote for the newest close: Dec-2029 calls (close 2026-12-22), strike grid (close 2026-12-22)"),
          lines)
    code, lines = run_import(clone, local)
    check("... and a run that finds nothing new files 0 and warns of nothing", code == 0 and lines[-1] ==
          "option quotes filed now: 0 (Dec-2029 calls 0 from 0 new replies, strike grid 0 from 0 new replies)", lines)
    (chain / "20261223T213356Z.json").write_text("{broken", encoding="utf-8")
    code, lines = run_import(clone, local)
    check("a refused reply shows as REFUSED and gives exit code 1", code == 1
          and any(x.startswith("quotes 20261223T213356Z.json: REFUSED") for x in lines), lines)

# External audit A13: a manifest path that leaves the data folder is refused; A10 pattern: a second different copy
# under the same name gets its own file, never an overwrite.
with tempfile.TemporaryDirectory() as tmp:
    clone, local = Path(tmp) / "research-captures", Path(tmp) / "data"
    cloud = clone / "roundhill"
    marker = put(clone, "escape.txt", b"marker")                        # outside the cloud data root
    abs_target = Path(tmp) / "abs.txt"
    absb = put(tmp, "abs.txt", b"absolute")
    rec = {"url": "u/m", "name": "m.csv", "source": "roundhill", "fetched_utc": "2026-10-17T04:00:00Z", "result": "saved"}
    manifest(cloud, [{**rec, **marker, "path": "../escape.txt"},
                     {**rec, **absb, "url": "u/abs", "path": abs_target.as_posix()}])
    n = cloud_import.import_files(clone, root=local)
    check("A13: a '..' or absolute manifest path is refused, and nothing lands outside the data folder",
          n == {"imported": 0, "already": 0, "refused": 2} and not (local.parent / "escape.txt").exists()
          and not (local / "escape.txt").exists(), n)
    check("A13: the path check itself", not cloud_import.safe_relative("../x", local)
          and not cloud_import.safe_relative("C:/x", local) and cloud_import.safe_relative("raw/a/b.csv", local))
    check("B10e: Windows device names and alternate data streams are refused",
          not any(cloud_import.safe_relative(p, local) for p in ("NUL", "raw/CON.csv", "raw/a.csv:ads", "raw/com1")))
with tempfile.TemporaryDirectory() as tmp:
    clone, local = Path(tmp) / "research-captures", Path(tmp) / "data"
    cloud = clone / "roundhill"
    rel = "raw/roundhill/2026-10-17/xx_daily.csv"
    v1 = put(cloud, rel, b"cloud v1\n")
    put(local, rel, b"local\n")
    put(local, "raw/roundhill/2026-10-17/xx_daily__cloud.csv", b"an older cloud copy\n")
    manifest(local, [])
    manifest(cloud, [{"url": "u/xx", "name": "xx_daily.csv", "source": "roundhill",
                      "fetched_utc": "2026-10-17T04:00:00Z", "result": "saved", **v1}])
    cloud_import.import_files(clone, root=local)
    check("a second name collision gets a new file (__cloud2), and both earlier copies keep their bytes",
          (local / "raw/roundhill/2026-10-17/xx_daily__cloud2.csv").read_bytes() == b"cloud v1\n"
          and (local / "raw/roundhill/2026-10-17/xx_daily__cloud.csv").read_bytes() == b"an older cloud copy\n"
          and (local / rel).read_bytes() == b"local\n")
