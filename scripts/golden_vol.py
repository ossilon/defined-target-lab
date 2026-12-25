#!/usr/bin/env python3
"""The golden files of findings F23 to F27: the aggregates that each study printed, one small JSON each.

    py -I scripts\\vol_holdout_study.py <closes CSV> --data-as-of 2026-10-23 > f23.txt
    py -I scripts\\golden_vol.py F23 f23.txt                                                 From target_funds/.
    py -I scripts\\golden_vol.py audit_v031 <report> <stage 1> <stage 4> <verifier> <stage 1 text>     (the author only)

Plain words
- A golden file keeps the numbers of a published result, so a test can compare the text of FINDINGS.md with them
  (tests/test_golden_vol.py). Without it a wrong digit in the text passes every test.
- No number is typed here: this script cuts each one out of the study's saved output. It first checks that the output
  is the published one: its SHA-256 must be the output fingerprint of a run manifest in results/manifests.
- "tables" holds {table: {row label: the numbers of the row, in print order}}, "numbers" holds {name: number or list}.
  All are aggregates (errors, medians, shares, fitted parameters); no daily value is kept.
- audit_v031.json holds the aggregates that the independent audit of v0.3.1 added to F12 and F24 to F26. The report and
  its scripts are private, because they stand beside licensed data. So a reader cannot make this file again. It still
  shows that the text gives the audit's numbers. "source_sha256" is the fingerprint of the private files.
- The scan (scripts/scan_identifiers.py) refuses a golden file with a date in a key or with a long list.
- F25 comes from the short mode (--skip-identities): the numbers of the accuracy target's two identities are not here.
"""
import hashlib
import json
import math
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MANIFESTS, GOLDEN = REPO / "results" / "manifests", REPO / "results" / "golden"
STUDY = {"F23": "vol_holdout_study", "F24": "vol_twofactor_study", "F25": "xx_dynamics_study", "F26": "marking_d_study",
         "F27": "xx_vs_listed_study"}
AUDIT = "audit_v031"
KIND, AUDIT_KIND = "golden aggregates", "audit aggregates"
NUMBER = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?:e[-+]\d+)?")      # "5-95%" gives 5 and 95, not -95


def numbers(text):
    """Every number in `text`, in order; thousands separators and a leading + are dropped."""
    return [float(m.replace(",", "")) for m in NUMBER.findall(text)]


def rows(text, title, labels=1):
    """{label: numbers} of the first table after the line that contains `title` (its first `labels` cells = label)."""
    lines = text[text.index(title):].splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("|---"))
    out = {}
    for line in lines[at + 1:]:
        if not line.strip():
            break
        if line.startswith("| "):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            key = " | ".join(cells[:labels])
            if key in out:
                raise ValueError(f"the row {key!r} is in the table twice")
            out[key] = numbers(" | ".join(cells[labels:]))
    return out


def found(text, pattern, n=None):
    """The numbers of the pattern's groups. The pattern must match exactly once."""
    hits = re.findall(pattern, text)
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} matches (one expected) of {pattern}")
    got = [float(x.replace(",", "")) for x in (hits[0] if isinstance(hits[0], tuple) else hits)]
    return got[0] if len(got) == 1 else got


X = r"([-+]?[\d,]+(?:\.\d+)?(?:e[-+]\d+)?)"                                   # one number


def f23(t):
    tables = {"indices": rows(t, "The term structure out of sample"), "accuracy": rows(t, "The accuracy target:"),
              "weekly": rows(t, "The mystery test", 2)}
    n = {"fit days": found(t, rf"Stage 1, the term structure: {X} days"),
         "kappa": found(t, rf"  kappa {X} \("), "long-run vol": found(t, rf"theta [\d.]+, long-run vol {X}% \(5-95%"),
         "refits, above 100%": found(t, rf"of {X} refits converged; {X} put"),
         "fit RMSE VIX": found(t, rf"in-sample RMSE \(vol points\): VIX {X},"),
         "fit RMSE VIX1Y": found(t, rf"in-sample RMSE \(vol points\): .*VIX1Y {X}\n"),
         "trades": found(t, rf"the smile: {X} trades"),
         "B: long-run vol, eta, rho": found(t, rf"B \(trade anchor\): .*long-run vol {X}%\), eta {X}, rho {X};"),
         "B: RMSE": found(t, rf"B \(trade anchor\): .*in-sample RMSE {X} vol"),
         "test days": found(t, rf"The accuracy target: {X} days"),
         "pairs over a week, pairs": found(t, rf"more than one week: {X} of {X}\)"),
         "probe daily: days, slope, SE": found(t, rf"daily \({X} days\): slope {X} \(SE {X}\)"),
         "probe weekly: slope, SE": found(t, rf"weekly \(\d+ weeks\): slope {X} \(SE {X}\)")}
    return tables, n, re.search(r"VERDICT: (\w+)", t).group(1)


def f24(t):
    tables = {"indices": rows(t, "(i) states from VIX and VIX3M only"), "accuracy": rows(t, "The accuracy target:"),
              "weekly": rows(t, "The mystery test", 2)}
    first, half, fast, c2, cost = found(t, rf"start \(5\.0, .*?kappa1 {X} \(half-life {X} days\), theta1 [\d.]+ \(fast "
                                           rf"long-run vol {X}%\), .*slow drift c2 {X} a year; cost {X}\n")
    band = found(t, rf"theta1 {X} to {X}; kappa2 [\d.e-]+ to")
    held = found(t, rf"kappa2 0\.1 held: cost {X};")
    n = {"kappa1": first, "half-life": half, "fast long-run vol": fast, "slow drift": c2,
         "fast long-run vol, 5-95%": [round(100 * math.sqrt(x), 2) for x in band],
         "slow drift, 5-95%": found(t, rf"; c2 {X} to {X}\n"),
         "refits at the floor": found(t, rf"refits converged; {X} at the boundary"),
         "cost of a slow speed of 0.1, percent": round(100 * (held / cost - 1), 2),
         "fit RMSE VIX": found(t, rf"two factors: cost .*RMSE VIX {X},"),
         "fit RMSE VIX1Y": found(t, rf"two factors: cost .*VIX1Y {X}\n"),
         "trades": found(t, rf"the smile: {X} trades"),
         "B2: drift, SE, eta, rho, RMSE": [found(t, rf"B2 \(trade anchor\): .*{p}") for p in (
             rf"theta2 {X} a year", rf"a year \(SE {X}\)", rf"eta {X} \(", rf"rho {X} \(", rf"RMSE {X} vol")],
         "C2: RMSE": found(t, rf"C2 \(time-series eta\): .*in-sample RMSE {X} vol"),
         "B2 closer, days": found(t, rf"B2 closer on {X} of {X} days"),
         "against F23: mean, SE": found(t, rf"B2 against one factor B \(step 4\): .*errors {X}; SE from \d+ weekly blocks {X}"),
         "against the constant: mean, SE": found(t, rf"B2 against constant 16.6%: .*errors {X}; SE from \d+ weekly blocks {X}"),
         "weekly blocks": found(t, rf"B2 against constant 16.6%: .*SE from {X} weekly"),
         "RMSE with the fast level at 5%, 95%": [found(t, rf"bootstrap {p}% .*: RMSE {X}, mean") for p in ("5", "95")],
         "eta weekly: fast, slow, pooled": found(t, rf"weekly \(\d+ innovations\): fast {X}, slow {X}, pooled {X};"),
         "eta daily: fast, slow, pooled": found(t, rf"daily \(noise check\) .*: fast {X}, slow {X}, pooled {X};"),
         "probe traded: slope, SE": found(t, rf"traded: slope {X} \(SE {X}\)"),
         "probe B: slope, SE": found(t, rf"model-implied, one factor B: slope {X} \(SE {X}\)"),
         "probe B2: slope, SE": found(t, rf"model-implied, two factors B2: slope {X} \(SE {X}\)")}
    return tables, n, re.search(r"VERDICT: (\w+)", t).group(1)


def f25(t):
    if "--skip-identities" not in t:
        raise ValueError("F25's golden file comes from the short mode (--skip-identities)")
    tables = {"rows": rows(t, "| marking | P(end > start)"), "crush": rows(t, "The vol crush")}
    gap = t[t.index("martingale gap, bare option"):].splitlines()[1:5]
    tables["martingale gap"] = {line.split("|")[1].strip(): numbers(line.split("|", 2)[2].replace("+/- ", ""))
                                for line in gap}
    sessions = found(t, rf"XX, {X} sessions")
    paths = found(t, rf"\| dynamics M5 \({X} paths\)")
    n = {"VIX, VIX3M, VIX6M, VIX1Y": found(t, rf"VIX {X}, VIX3M {X}, VIX6M {X}, VIX1Y {X}\n"), "paths": paths}
    for name in ("M5", "M6"):
        n[f"{name}: vol at the strike"] = found(t, rf"{name}: state .*strike {X}%")
        n[f"{name}: starting NAV"] = found(t, rf"{name}: starting NAV {X} ")
        n[f"{name}: marks outside the grid, percent"] = round(
            100 * found(t, rf"{name}: starting NAV .*by COS: {X};") / (paths * sessions), 4)
    return tables, n, None


def f26(t):
    slide = {}
    for line in t[t.index("Measured slide of each marking"):].splitlines()[1:6]:
        label, values = line.rsplit(":", 1)
        slide[label.strip()] = numbers(values)
    tables = {"rows": rows(t, "| marking | largest drawdown"), "gaps": rows(t, "| gap |"), "slide": slide}
    n = {"lives, spans": found(t, rf"{X} synthetic XXs .*about {X} separate"),
         "D5: ratio, 5%, 95%": found(t, rf"  D5: {X} \({X} to {X}\)"), "D6: ratio, 5%, 95%": found(t, rf"  D6: {X} \({X} to {X}\)")}
    return tables, n, None


def f27(t):
    """Only the numbers that FINDINGS.md gives: no value that could lead back to a single quote."""
    t = re.sub(r"(\|\n)(?!\|)", r"\1\n", t.replace("+/- ", ""))                # a blank line ends each table, for rows()
    half = {"n1": rows(t, "| prediction | all (47)"), "n2": rows(t, "| prediction | all (34)")}
    n_large, n_listed = found(t, rf"\| large days \({X}\) \| large falls \(13\)"), found(t, rf"\| large days \({X}\) \| large falls \(9\)")
    error = {k: [v[3], v[4], v[6], half["n2"][k][3]] for k, v in half["n1"].items() if k in half["n2"]}
    listed = "6. full repricing + the listed vol change"
    error[listed] = [n_large - n_listed, half["n2"][listed][3]]

    def daily(title):
        got = found(t[t.index(title):].split("falls alone")[0], rf"D0 {X} {X} \[.*?\] \({X} days.*D1 {X} {X} \[.*?\] \({X} days"
                                                                rf".*D01 {X} {X} \[.*?\] \({X} days")
        return [got[i] for i in (0, 1, 3, 4, 6, 7, 2, 5, 8)]

    width = rows(t, "| gap change on large days, points | D0")
    keep = ("closes with a half-spread up to 1.00 (37)", "against the Dec-2028 call")
    holders = {k: v for k, v in rows(t, "| holder | fall").items() if k != "translated twin"}
    tables = {"daily": {"gap": daily(" Gap change, points:"), "gap as NAV": daily(" The same as a NAV effect"),
                        "premium": daily(" Change of the premium, points of NAV:"), **{k: width[k] for k in keep}},
              "error": error, "holders": holders, "bridge": rows(t, "| step | fall"),
              "spans": {**{f"{k} sessions": found(t, rf"over {k} sessions: min {X}, median {X}, max {X} points \({X} over")
                           for k in (5, 10, 20)},
                        "every end": [found(t, rf"5 sessions or more later: min {X}, median {X}, max {X}, last {X} points "
                                               rf"\({X} end dates\)")[i] for i in (0, 1, 2, 4)]},
              "error by width": {"tighter": found(t, rf"tighter half of the Dec-2029 changes \(8\): old vol {X}, .* change {X}\n"),
                                 "wider": found(t, rf"wider half of the Dec-2029 changes \(7\): old vol {X}, .* change {X}\n"),
                                 "both calls": found(t, rf"Days with both \(13\): old vol {X}, .* {X}, .* {X}\n")}}
    clock = "\n| XX's mark at 16:15 |"
    n = {"median gap": found(t, rf"\| all closes \| \d+ \| {X} \("), "median half-spread": found(t, rf"\| all closes .*\| {X} \|\n"),
         "wander rule finds 0.10, percent": found(t, rf"0\.10: {X}%"),
         "discount: falls, rises, other": [-found(t, rf"  {p}: mean {X}%, median") for p in (
             "at the close of large falls", "at the close of large rises", "other days")],
         "14 days with a Dec-2028 change: errors": found(t, rf"Days with a Dec-2028 change \(14\): old vol {X}, .* change {X};"),
         "Dec-2029 half-spread: median, 90th, largest": found(t, rf"Dec-2029 10,000 call, points: median {X}, 90th percentile {X}, "
                                                              rf"maximum {X}\n"),
         "largest quoted spread, percent of mid": found(t, rf"Quoted spread, .* maximum {X}\n"),
         "Dec-2028 median half-spread": found(t, rf"Dec-2028 10,000 call: .*: median {X}, 90th"),
         "tighter half: gap, interval": found(t, rf"tighter half of the large-day changes .*: {X} {X} \["),
         "wider half: gap, interval": found(t, rf"wider half of the large-day changes .*: {X} {X} \["),
         "whole fall: actual, rungs 1, 2, 4, 6": found(t, rf"one span: actual {X}%; predicted rung 1 {X}%, rung 2 {X}%, rung 4 "
                                                       rf"{X}%, rung 6 {X}%"),
         "gap over the fall: Dec-2029, Dec-2028": found(t, rf"Gap change, fall: to the Dec-2029 call {X}, to the Dec-2028 call "
                                                        rf"{X} points"),
         "end result, XX less call": found(t, rf", last {X} points"),
         "coverage, lowest and highest": [f(found(t, rf"quote width: D0 {X}% to {X}%, D1 {X}% to {X}%, D01 {X}% to {X}%"))
                                          for f in (min, max)],
         "clock: RMS at the close, at 16:15, changes": [found(t, rf"the official close {X} \("), found(t, rf"16:15 {X} \("),
                                                        found(t, rf"clock time, RMS % \({X} changes")],
         "clock: vol RMS, largest": found(t, rf"vol at the close: RMS {X}, largest {X} points"),
         "clock: repricing error at 16:00, 16:15": found(t, rf"all 40 changes {X} / {X};"),
         "clock: RMS premium, both times": found(t, rf"moved back to the close: {X}% / {X}%"),
         "clock: discount in falls, both times": [-x for x in found(t, rf"large falls \(11\): {X}% / {X}%")],
         "clock: mark at 16:15, D0": numbers(t[t.index(clock) + len(clock):])[:2],
         "clock: both sides, D0": numbers(t[t.index("\n| both sides at their own clock time |") + 40:])[:2]}
    return tables, n, None


def audit(report, stage1, stage4, verifier, stage1_text):
    """The aggregates of the audit that FINDINGS.md quotes, cut out of its private files."""
    flat = lambda t: " ".join(t.replace("**", "").split())  # noqa: E731
    r, v, s1, s4 = flat(report), flat(verifier), flat(stage1), flat(stage4)
    size = found(r, rf"falls of 0 to 10%, {X} / {X}; 10% or more, {X} / {X}; 20% or more, {X} / {X} \(one")
    vix1y = found(v, rf"For 0\.77 x VIX1Y the three numbers are {X}, {X} and {X}\.")
    tail = found(flat(stage1_text), rf"99%: {X}%, {X}% and {X}% \(M5\); {X}%, {X}% and {X}% \(M6\)")
    family = {m: found(s1, p + rf" {X} / {X} / {X} / {X}") for m, p in (
        ("Observed", "VIX1Y are"), ("M5", "M5's are"), ("M6", "own values are"))}
    halves = rows(stage4, "| Period | Days | Mean error")["First 27 / last 27 days"]
    tables = {"slide of the listed call": rows(report, "| Pairs | With the closing index"),
              "slide on equal terms": rows(report, "| Spacing | Listed call"),
              "error by quarter": rows(report, "| Period | Days | Mean error"),
              "error, first and last 27 days": {"B2": halves[4:6], "constant": halves[6:8]},
              "indices of the models": family,
              "size of the fall": {k: [size[2 * i], size[2 * i + 1], vix1y[i]] for i, k in enumerate(
                  ("0 to 10%", "10% or more", "20% or more"))}}
    n = {"last trade: hours, percent after it": found(r, rf"a median {X} hours earlier, and {X}% of the day"),
         "spring 2025: slide, SE, pairs": found(r, rf"gives about \+1 \({X}, SE {X}, {X} pairs\)"),
         "other pairs: slide, SE": found(r, rf"All other pairs give {X} \({X}\)"),
         "vols at the trades": found(r, rf"should read {X}% \(03-07\), {X}% \(04-07\), {X}% \(04-08\), {X}% \(04-09\)"),
         "vols of the first version": found(r, rf"example is wrong: {X}%, {X}%, {X}% should"),
         "from the high: fall, vol": found(v, rf"04-07 the S&P fell {X}% and the vol rose {X} points"),
         "NAV fall at 1.0, 0.3, 0": found(r, rf"takes the NAV down {X}% at \+1\.0, about {X}% at \+0\.3 and {X}% at 0"),
         "SE of the closing slide: first, robust": found(r, rf"SEs \({X} becomes about {X} for"),
         "slide rule RMSE at 1.0, 0.3, 0": found(v, rf"RMSE {X} at slide 1\.0, {X} at 0\.3 and {X} at 0,"),
         "RMSE in 2025 and 2026": found(r, rf"RMSE {X} on those 18 days, {X} on the 36 days"),
         "robust SE: F23": found(r, rf"\| Gain over F23's model, -0\.38 \| 0\.05 \| {X} \|"),
         "robust SE: constant, low, high": found(r, rf"\| about {X} \({X} to {X} by method\)"),
         "robust SE: slopes, difference": found(r, rf"\| {X} and {X} \| difference {X} \(SE {X}\)"),
         "slope at the trade: test, full, pairs": found(r, rf"the slopes are {X} \({X}\) and {X} \({X}, {X} pairs\)"),
         "eta: smile, SE, 2009, 2020, July 2020": found(r, rf"The smile needs {X} \(SE {X}, .*?\)\. The indices give {X} for 2009 "
                                                         rf"to 2019, {X} for .*?, and {X} for the same span"),
         "M6 drifts: states, prices": found(r, rf"a slow drift of {X} a year \(from the indices\) and prices with {X} \("),
         "one-year index gap: M6, M5": [found(r, rf"by {X} points on average"), found(r, rf"M5's mean gap is {X}\.")],
         "collapse: M5, M6": [found(r, rf"That is {X} points of M5's"), found(r, rf"and {X} points of M6's")],
         "beats SPY without it": found(r, rf"Without it: {X}% and {X}%"),
         "fall of 50%: M5, M6, constant": found(r, rf"the model puts {X}% \(M5\) and {X}% \(M6\) on a fall of 50% or more; a "
                                                rf"constant vol gives {X}%"),
         "fall of 90%: M5, M6": [tail[1], tail[4]],
         "lowest strike: M5, M6": found(r, rf"strikes start at {X} \(M5\) and {X} \(M6\)"),
         "M5 less the call: trades, week": found(r, rf"between trades \(by {X}, SE {X}\) and weekly \(by {X}, SE {X}\)"),
         "M5 at 63 sessions": found(r, rf"no difference is established \({X}, SE {X}\)"),
         "M6 less: trades, 63 sessions": found(r, rf"M6 does react less \(by {X}, SE {X}; by {X}, SE {X}, at 63"),
         "VIX1Y rule: trades, 63 sessions": found(v, rf"0\.77 x VIX1Y moves {X} between trades and {X} at 63 sessions"),
         "after the freeze: call, M5, M6": found(r, rf"daily slide {X} \({X}\) listed, {X} \({X}\) M5, {X} \({X}\) M6"),
         "sell-off: index, call, M5, M6": found(v, rf"the S&P 500 fell {X}%; the listed vol fell {X} points, M5 fell {X} and M6 "
                                                rf"fell {X}\."),
         "peaks: start gap, D5, D6, C, ratios": found(r, rf"start NAV is {X}% below .*? median peak is {X} \(M5\) and {X} \(M6\) "
                                                      rf"against {X} \(C\)\. Life by life the ratio of peaks is {X} and {X}\."),
         "touch 2x: D5, D6, C": found(v, rf"{X}% \(D5\) and {X}% \(D6\) of the lives touch twice C's start NAV, against {X}%"),
         "new strike: ratio M5, M6": found(v, rf"the model's vol is {X} times \(M5\) and {X} times \(M6\)"),
         "new strike: within 10%": found(v, rf"it is within 10% on {X}% and {X}% of the days"),
         "new strike: within 20%": found(v, rf"of the days, and within 20% on {X}% and {X}%\."),
         "all sessions: within 10%": found(r, rf"Over all life-sessions M5 is within 10% on {X}%"),
         "ratio by time left: long, short": found(r, rf"mixes {X} \(more than 2\.2 years left\) with {X} \(under one year\)"),
         "daily slide with 2.2 years left": found(v, rf"per 10% fall \({X} with more than about 2\.2"),
         "five falls": found(v, rf"\(2011 {X}%, 2018 {X}%, 2020 {X}%, 2022 {X}%, 2025 {X}%, closing")}
    return tables, n


def build_audit(paths):
    """The record of the audit's aggregates, from its private files in the order of audit()."""
    texts = [Path(p).read_bytes().decode("utf-8-sig").replace("\r\n", "\n") for p in paths]
    tables, nums = audit(*texts)
    return {"kind": AUDIT_KIND, "source_sha256": hashlib.sha256("\0".join(texts).encode("utf-8")).hexdigest(),
            "tables": tables, "numbers": nums}


def build(finding, text):
    """The golden record of a study's output: `text` without its last lines about the manifest."""
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    names = sorted(p.name for p in MANIFESTS.glob(f"{STUDY[finding]}_*.json")
                   if json.loads(p.read_bytes())["output"]["sha256"] == sha)
    if not names:
        raise ValueError(f"no {STUDY[finding]} manifest has this output's fingerprint {sha[:10]}: not a published run")
    tables, nums, verdict = {"F23": f23, "F24": f24, "F25": f25, "F26": f26, "F27": f27}[finding](text)
    record = {"kind": KIND, "finding": finding, "study": STUDY[finding], "manifests": names, "output_sha256": sha,
              "tables": tables, "numbers": nums}
    if verdict:
        record["verdict"] = verdict
    return record


def main(argv):
    if len(argv) == 6 and argv[0] == AUDIT:
        record = build_audit(argv[1:])
    elif len(argv) == 2 and argv[0] in STUDY:
        text = Path(argv[1]).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
        record = build(argv[0], re.split(r"\nrun (?:manifest:|time [\d.]+ s; run manifest:)", text)[0])
    else:
        sys.exit("usage: py -I scripts\\golden_vol.py F23|F24|F25|F26|F27 <saved output>")
    GOLDEN.mkdir(parents=True, exist_ok=True)
    path = GOLDEN / f"{argv[0]}.json"
    path.write_bytes((json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    print(f"results/golden/{path.name}: from {', '.join(record.get('manifests', ['the audit']))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
