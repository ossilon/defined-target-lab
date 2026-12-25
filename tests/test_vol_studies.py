"""The volatility studies' windows, inputs and manifests (scripts/study_inputs.py and the scripts that use it).

Why (audit of v0.3.1, S6-7, S2-4, S3-6, S7-8): the end of the fit window could move into the test window with every
test green; the manifests of F23 to F25 named no input file; a rerun read newer files and printed other numbers; and
a rerun of the parameter script could overwrite the frozen FC2 parameters.

Judges: the dates are read from the protocol's own text (the docstring that was committed before the numbers), not
from the constants; the data folder is a made-up one with two dated copies of a file, whose hashes hashlib computes
here; the rerun of each study on the data versions of 2026-10-23 must have the output fingerprint of the first run.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

from _harness import ROOT, check, raises

sys.path.insert(0, str(ROOT / "scripts"))

import m5_parameters as m5  # noqa: E402
import study_inputs  # noqa: E402
import vol_holdout_study as h4  # noqa: E402
import vol_twofactor_study as h5  # noqa: E402

# 1. The holdout dates, from the protocol's text
text = " ".join(h4.__doc__.split())
DAY = r"(\d{4}-\d\d-\d\d)"


def dates_after(pattern):
    found = re.findall(pattern, text)
    if len(found) != 1:
        return f"{len(found)} matches of {pattern!r}"
    return [date.fromisoformat(d) for d in (found[0] if isinstance(found[0], tuple) else found)]


vix_fit = dates_after(rf"Stage 1, the term structure\. Fit window {DAY} to {DAY}")
vix_test = dates_after(rf"Out of sample, {DAY} to the last day")
trade_fit = dates_after(rf"Stage 2, the smile\. Fit window: trade dates {DAY} to {DAY}")
trade_test = dates_after(rf"Test window: trade dates {DAY} to the last trade")
check("stage 1's fit window and its test start are the protocol's dates",
      (list(h4.FIT_VIX), [h4.TEST_VIX_START]) == (vix_fit, vix_test), (h4.FIT_VIX, h4.TEST_VIX_START, vix_fit, vix_test))
check("stage 2's fit window and its test start are the protocol's dates",
      (list(h4.FIT_TRADES), [h4.TEST_TRADES_START]) == (trade_fit, trade_test),
      (h4.FIT_TRADES, h4.TEST_TRADES_START, trade_fit, trade_test))
check("no day is in a fit window and in its test window", h4.FIT_VIX[0] < h4.FIT_VIX[1] < h4.TEST_VIX_START
      and h4.FIT_TRADES[0] < h4.FIT_TRADES[1] < h4.TEST_TRADES_START)
check("the two-factor study uses the same four windows",
      (h5.FIT_VIX, h5.TEST_VIX_START, h5.FIT_TRADES, h5.TEST_TRADES_START)
      == (h4.FIT_VIX, h4.TEST_VIX_START, h4.FIT_TRADES, h4.TEST_TRADES_START))
code = (ROOT / "scripts" / "m5_parameters.py").read_text(encoding="utf-8")
check("the parameter script writes no window of its own: it takes the holdout study's",
      "date(20" not in code and "h4.FIT_VIX" in code and "h4.FIT_TRADES" in code)
check("the minimum of 5 contracts is the protocol's", h4.MIN_CONTRACTS == int(
    re.search(r"on days with at least (\d+) contracts", text).group(1)))

# 2. Data versions by date, and the record of what was read
old_env = os.environ.get("DEFINEDTARGET_DATA")
old_repo = study_inputs.REPO
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root = Path(tmp) / "data"
    os.environ["DEFINEDTARGET_DATA"] = str(root)
    study_inputs.REPO = Path(tmp)                              # its results/manifests is where `recorded` writes
    copies = {"2026-10-20": b"DATE,CLOSE\n10/19/2026,20.0\n",
              "2026-12-01": b"DATE,CLOSE\n10/19/2026,20.0\n11/30/2026,31.0\n"}
    lines = []
    for day, body in copies.items():
        path = root / "raw" / "cboe" / day / "VIX_History.csv"
        path.parent.mkdir(parents=True)
        path.write_bytes(body)
        lines.append(json.dumps({"name": "VIX_History.csv", "result": "saved", "source": "cboe",
                                 "fetched_utc": f"{day}T10:00:00Z", "path": f"raw/cboe/{day}/VIX_History.csv",
                                 "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}))
    (root / "raw" / "manifest.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / "external").mkdir()
    (root / "external" / "bars.json").write_bytes(b"[1]")
    (root / "cache").mkdir()
    (root / "cache" / "table.npz").write_bytes(b"computed")
    closes = Path(tmp) / "closes.csv"
    closes.write_bytes(b"date,close\n")
    unread = Path(tmp) / "unread.csv"
    unread.write_bytes(b"never opened\n")

    def study(as_of):
        with study_inputs.recorded("demo", [], as_of, (), extra=[closes, unread]) as run:
            index = h4.load_index("VIX")
            for p in (root / "external" / "bars.json", root / "cache" / "table.npz", closes, closes):
                p.read_bytes()
            (root / "written.json").write_text("{}", encoding="utf-8")
            print(max(index))
        return index, json.loads(run["path"].read_bytes())

    sha = {day: hashlib.sha256(body).hexdigest() for day, body in copies.items()}
    index, rec = study(date(2026, 10, 23))
    check("--data-as-of 2026-10-23 reads the copy of 2026-10-20, not the newer one", index == {date(2026, 10, 19): 0.2}, index)
    check("... the manifest names that copy, the working file and the command-line file, with their SHA-256",
          {k: v["sha256"] for k, v in rec["inputs"].items()} == {
              "raw/cboe/2026-10-20/VIX_History.csv": sha["2026-10-20"], "closes.csv": hashlib.sha256(b"date,close\n").hexdigest(),
              "external/bars.json": hashlib.sha256(b"[1]").hexdigest()}, rec["inputs"])
    check("... and the date is in its settings", rec["settings"] == {"data_as_of": "2026-10-23"}, rec["settings"])
    index, rec = study(None)
    check("without the option the newest copy is read and named", len(index) == 2 and rec["settings"] == {"data_as_of": None}
          and rec["inputs"]["raw/cboe/2026-12-01/VIX_History.csv"]["sha256"] == sha["2026-12-01"], rec)
    index, _ = study(date(2026, 12, 1))
    check("a copy saved during the day itself counts", len(index) == 2)
    raises("a date before the first copy stops with a clear error", lambda: study(date(2026, 10, 1)), "no copy of VIX_History.csv")
    saved = sorted((Path(tmp) / "results" / "manifests").iterdir())

    def no_data():
        with study_inputs.recorded("empty", [], None, ()):
            print("numbers from nowhere")
    raises("a study that reads no data file stops with an error", no_data, "read no data file")
    check("... and writes no manifest", sorted((Path(tmp) / "results" / "manifests").iterdir()) == saved)

    # 3. The frozen parameters are never rewritten
    frozen = root / "fc2_parameters.json"
    first = m5.save("the fit\n", root)
    stamp = frozen.stat().st_mtime_ns
    again = m5.save("the fit\n", root)
    check("the same fit again prints the same line and writes nothing", first == again and stamp == frozen.stat().st_mtime_ns
          and frozen.read_text(encoding="utf-8") == "the fit\n", (first, again))
    line = m5.save("another fit\n", root)
    others = [p for p in root.glob("fc2_parameters_*.json")]
    check("another fit leaves the frozen file alone and goes to a file of its own", frozen.stat().st_mtime_ns == stamp
          and frozen.read_text(encoding="utf-8") == "the fit\n" and len(others) == 1
          and others[0].read_text(encoding="utf-8") == "another fit\n" and others[0].name in line, (line, others))
study_inputs.REPO = old_repo
if old_env is None:
    os.environ.pop("DEFINEDTARGET_DATA")
else:
    os.environ["DEFINEDTARGET_DATA"] = old_env

ap = argparse.ArgumentParser()
study_inputs.add_as_of(ap)
check("--data-as-of takes a date", ap.parse_args(["--data-as-of", "2026-10-23"]).data_as_of == date(2026, 10, 23))

# 4. The committed manifests: each study has a run that names its data, with the output of the first run
FAMILY = [f"/{n}_History.csv" for n in h4.INDICES]
TRADES = FAMILY + ["external/listed_bars/", "raw/treasury/", "/spy_dividends.csv", "SP_SPX_daily.csv"]
FOLDER = ROOT / "results" / "manifests"
for name, needs, same in (("vol_holdout_study", TRADES, True), ("vol_twofactor_study", TRADES, True),
                          ("m5_parameters", TRADES, True), ("marking_d_study", FAMILY, True),
                          ("slide_rule_test", ["/VIX1Y_History.csv"], True), ("xx_dynamics_study", FAMILY, False)):
    runs = [json.loads(p.read_bytes()) for p in sorted(FOLDER.glob(f"{name}_20*.json"))]
    full = [r for r in runs if r["settings"].get("data_as_of")]
    check(f"{name}: a committed run with fixed data versions names its inputs ({len(full[-1]['inputs']) if full else 0} files)",
          bool(full) and all(any(need in label for label in full[-1]["inputs"]) for need in needs),
          sorted(full[-1]["inputs"]) if full else "no such manifest")
    if same:
        check("... and its output is the output of the first run", bool(full)
              and full[-1]["output"] == runs[0]["output"], [r["output"]["sha256"][:10] for r in runs])
