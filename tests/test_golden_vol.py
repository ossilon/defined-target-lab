"""FINDINGS.md, README.md and docs/MODELS.md against the golden files (results/golden/*.json, written by
scripts/golden_vol.py from the output of the studies F23 to F27 and from the record of the independent audit): a wrong
digit in the text, or an old number after a new run, fails here.

For the writer: how a pin finds its number
- A section starts at "**F23." and ends at the next "**F" heading.
- TABLES: the table whose header's FIRST cell is the given word, then the row whose first cell is the given label. All
  numbers of the row must agree, in the order of the columns. Column titles may change; labels and column order may not.
- PROSE: the words of the pin (upper or lower case), then the golden numbers in this order within the next 400
  characters of the same paragraph or list item. Other words and other numbers may stand between them. A pin written
  as ((words, n), ...) looks only n characters past its words, where a near number would let a wrong digit pass.
- A number agrees if it is the golden number rounded to the decimals that the text shows (0.0195 for 0.01948).
- AUDIT_TABLES and AUDIT_PROSE do the same with audit_v031.json, the numbers that the audit of 2026-12-25 added to F12
  and F24 to F26. DOCS pins the headline numbers of README.md and docs/MODELS.md, each to the file it comes from.
- To reword a pinned label or phrase, change it here too. To change a number, run the study and golden_vol.py.
The "moves" checks change each golden number by three units of the last digit shown: every pin must then fail, so no
pin passes by an accident of other numbers near it. (With two units, two pins of F24 find a neighbor: 0.42 after 0.40,
and 54 after 52. An error of exactly that kind in those two sentences would pass.)

Changed 2026-12-25 with the corrected text of F24 (an independent audit; no golden number changed): the pin "A bias of"
is now "B2's mean error is", because the error is a mean of a growing error and not a steady bias; the pin of the weekly
test also reads the full-history slope, which the first text left out.

Not covered:
- F12: the table of the first version, the number of trades and the scenario of 4.6 points.
- F23: the numbers that the audit added.
- F24: the bootstrap ranges of eta by period and the fast factor by period (no saved record has them), the RMSE of the
  constant in 2026, and the counts of days with a fast variance of 0.
- F25: the two identities (100 million paths, about 4 hours; the short mode leaves them out), the standard errors of the
  crush medians and the crush with 1.2 million paths.
- F27: the counts of the sensitivities and the listed spread in log points.
- The coverage numbers of F12 and F24: tests/test_serial_errors.py pins them.
"""
import json
import re
import sys

from _harness import ROOT, check, raises

sys.path.insert(0, str(ROOT / "scripts"))
import golden_vol as gv  # noqa: E402

TEXT = (ROOT / "FINDINGS.md").read_text(encoding="utf-8").replace("\r\n", "\n")
WEEK = "test window (54) | "
MODELS_F26 = {"A constant vol": "A constant vol", "B slide rule (1 point per 10% fall)": "B slide rule (1 pt per -10%)",
              "C 0.77 x VIX1Y of each day": "C real VIX1Y x 0.77", "D5 dynamics model M5": "D5 dynamics model M5",
              "D6 dynamics model M6": "D6 dynamics model M6"}
# finding: [(first header cell, golden table, {label in FINDINGS.md: label in the golden file}, columns or None = all)]
TABLES = {
    "F23": [("Index", "indices", {n: n for n in ("VIX3M", "VIX6M", "VIX1Y")}, None),
            ("Prediction", "accuracy", {
                "Model B (primary)": "model B (primary)", "Model A": "model A", "Constant 16.6%": "constant 16.6%",
                "Sticky strike plus the change of VIX1Y": "sticky strike + level shift", "0.77 x VIX1Y": "0.77 x VIX1Y",
                "Slide rule (1.0 point per 10% fall)": "slide rule (1.0 per -10%)"}, None),
            ("Reading", "weekly", {
                "Fitted dynamics (B)": WEEK + "dynamics (B)", "Sticky strike (no change)": WEEK + "sticky strike",
                "Slide rule": WEEK + "slide rule", "Change of VIX1Y": WEEK + "level shift"}, None)],
    "F24": [("Index", "indices", {n: n for n in ("VIX6M", "VIX1Y")}, None),
            ("Prediction", "accuracy", {
                "Two factors B2 (primary)": "two factors B2 (primary)",
                "Two factors A2 (slow drift from the indices)": "two factors A2",
                "Two factors C2 (eta from the indices; a diagnostic)": "two factors C2 (time-series eta)",
                "One factor B (F23; reproduced)": "one factor B (step 4)", "Constant 16.6%": "constant 16.6%",
                "Sticky strike plus the change of VIX1Y": "sticky strike + level shift", "0.77 x VIX1Y": "0.77 x VIX1Y",
                "Slide rule (1.0 point per 10% fall)": "slide rule (1.0 per -10%)"}, None)],
    "F25": [("Marking", "rows", {
                "Constant vol 16.6% (F17)": "constant vol 16.6% (F17; 1M paths)",
                "Slide rule (F17)": "slide rule 1 pt (F17; 1M paths)",
                "Dynamics model M5": "dynamics M5 (200,000 paths)", "Dynamics model M6": "dynamics M6 (200,000 paths)"},
             (0, 1, 3, 4, 5, 7, 8, 10, 11)),
            ("Marking", "crush", {"M5": "dynamics M5", "M6": "dynamics M6"}, (0, 1, 2, 4, 5, 6, 8, 9, 10)),
            ("Marking", "crush", {"Slide rule": "slide rule 1 pt"}, None)],
    "F26": [("Marking", "rows", MODELS_F26, None),
            ("Marking", "slide", {"C 0.77 x VIX1Y": "C real VIX1Y x 0.77", "D5": "D5 dynamics model M5",
                                  "D6": "D6 dynamics model M6"}, None)],
}
# finding: [(words in FINDINGS.md, golden numbers that follow them: a name in "numbers", with [i, ...] to choose, or
#            (table, row, [i, ...]))]
PROSE = {
    "F23": [("Stage 1 fits the VIX family", "fit days"),
            ("puts kappa at", "kappa", "long-run vol"),
            ("upper end for that vol", ("refits, above 100%", [1, 0])),
            ("RMSE in the fit window is", "fit RMSE VIX", "fit RMSE VIX1Y"),
            ("Stage 2 fits the smile to", "trades"),
            ("takes the long-run level from the trades", "B: long-run vol, eta, rho", "B: RMSE"),
            ("The accuracy target uses", "test days"),
            ("Most of the error of B is a bias of", ("accuracy", "model B (primary)", [1])),
            ("The belief probe regresses", ("probe daily: days, slope, SE", [1, 2, 0]), "probe weekly: slope, SE"),
            ("thin trading; the last trade", "pairs over a week, pairs",
             ("weekly", "test window, one-week pairs only (29) | dynamics (B)", [0, 1]))],
    "F24": [("The fast factor has a speed of", "kappa1", "half-life", "fast long-run vol", "fast long-run vol, 5-95%"),
            ("speed goes to its floor in all", "refits at the floor", "slow drift", "slow drift, 5-95%"),
            ("A slow speed of 0.1 costs", "cost of a slow speed of 0.1, percent"),
            ("RMSE in the fit window is", "fit RMSE VIX", "fit RMSE VIX1Y"),
            ("Stage 2 fits the smile to", "trades"),
            ("takes the slow drift from the trades", "B2: drift, SE, eta, rho, RMSE"),
            ("than F23's model on", "B2 closer, days"),
            ("uses standard errors from", "weekly blocks"),
            ("the mean difference of squared errors is", "against F23: mean, SE"),
            ("Against the constant it is", "against the constant: mean, SE"),
            ("B2's mean error is", ("accuracy", "two factors B2 (primary)", [1])),
            ("B2's RMSE stays at", ("RMSE with the fast level at 5%, 95%", [0])),
            ("B2's change error is", ("weekly", WEEK + "dynamics, two factors B2", [0, 1, 2]),
             ("weekly", WEEK + "dynamics, one factor B", [1, 2]),
             ("weekly", "full history (97) | dynamics, two factors B2", [1, 2])),
            ("belief-probe slope is", "probe B2: slope, SE", "probe B: slope, SE", "probe traded: slope, SE"),
            ("The time series of the indices gives eta", "eta weekly: fast, slow, pooled", "eta daily: fast, slow, pooled"),
            ("the fit to the trades is worse", ("B2: drift, SE, eta, rho, RMSE", [4]), "C2: RMSE",
             ("accuracy", "two factors C2 (time-series eta)", [0]))],
    "F25": [("The state of that day comes from its VIX family", "VIX, VIX3M, VIX6M, VIX1Y"),
            ("The vol of the model at XX's strike is", "M5: vol at the strike", "M6: vol at the strike"),
            ("the model NAV at the start is", "M5: starting NAV", "M6: starting NAV"),
            ("at sessions 100, 400 and 700 is", ("martingale gap", "slide rule 1 pt", [0, 2, 4])),
            ("For M5 it is", ("martingale gap", "dynamics M5", [0, 2, 4])),
            ("and for M6", ("martingale gap", "dynamics M6", [0, 2, 4])),
            ("The table grid left", "M5: marks outside the grid, percent", "M6: marks outside the grid, percent")],
    "F26": [("This study uses the", ("lives, spans", [0])), ("That is about", ("lives, spans", [1])),
            ("has a median of", "D5: ratio, 5%, 95%", "D6: ratio, 5%, 95%"),
            ("The median highest NAV is", ("rows", "D5 dynamics model M5", [4]), ("rows", "C real VIX1Y x 0.77", [4])),
            ("Over 63 sessions M5 hardly raises that vol in a fall", ("slide", "D5 dynamics model M5", [1, 0]))],
    "F27": [(("The median gap is", 100), "median gap", "median half-spread"),
            ("the test finds a random walk of", "wander rule finds 0.10, percent"),
            ("The mean discount to NAV was", "discount: falls, rises, other"),
            ("the Dec-2028 call cut the error from", "14 days with a Dec-2028 change: errors"),
            ("In made-up samples they held the truth about", "coverage, lowest and highest"),
            ("The half-spread of the Dec-2029 call has a median of", ("Dec-2029 half-spread: median, 90th, largest", [0]),
             ("Dec-2029 half-spread: median, 90th, largest", [1, 2]), "largest quoted spread, percent of mid"),
            ("the change of the gap was", "tighter half: gap, interval"),
            ("with the wider quotes it was", "wider half: gap, interval"),
            ("The Dec-2028 10,000 call has a median half-spread of", "Dec-2028 median half-spread"),
            ("Over the whole fall NAV lost", ("minus", ("whole fall: actual, rungs 1, 2, 4, 6", [0])),
             ("whole fall: actual, rungs 1, 2, 4, 6", [1, 2, 3, 4])),
            ("gave nearly the same result. The difference is", "end result, XX less call",
             ("spans", "every end", [0, 2])),
            ("In the fall the gap to the Dec-2029 call rose by", "gap over the fall: Dec-2029, Dec-2028"),
            ("The step is also inside the listed quotes. It is", ("bridge", "the mark against the listed mid", [0])),
            ("The listed bid/ask spread took the listed holder from", ("holders", "listed call at mid", [0]),
             ("holders", "listed call, buy at ask, sell at bid", [0])),
            ("The daily changes differ by", ("clock: RMS at the close, at 16:15, changes", [1, 0, 2])),
            (("With SPY at 16:15, the error of full repricing falls from", 20), "clock: repricing error at 16:00, 16:15"),
            ("The vol of XX's mark shifts by", "clock: vol RMS, largest"),
            ("the RMS premium falls from", "clock: RMS premium, both times", "clock: discount in falls, both times"),
            ("With both sides at their own time, the change of the gap on the day stays at", "clock: both sides, D0"),
            ("With only the mark at 16:15 it is", "clock: mark at 16:15, D0")],
}
TABLES["F27"] = [
    ("Average over large days", "daily", {
        "Change of the gap (vol points)": "gap", "The same change (% of NAV)": "gap as NAV",
        "After the look: only half-spreads up to 1.0 point": "closes with a half-spread up to 1.00 (37)",
        "After the look: gap to the Dec-2028 10,000 call": "against the Dec-2028 call",
        "Change of the premium (% of NAV)": "premium"}, None),
    ("Prediction from the previous close", "error", {
        "Elasticity times the SPY move": "1. elasticity x SPY move", "... plus gamma": "2. + gamma",
        "... plus time, rates and the dividend": "3. + time, rates, ex-date dividend",
        "Full repricing at the old vol": "4. full repricing, old vol",
        "Full repricing with a slide of 1.0 point per 10% fall": "5. full repricing + the F12 slide",
        "Full repricing with the Dec-2029 vol change": "6. full repricing + the listed vol change"}, None),
    ("Sample", "error by width", {
        "8 changes with the tighter Dec-2029 quotes": "tighter", "7 changes with the wider Dec-2029 quotes": "wider",
        "13 changes with both calls": "both calls"}, None),
    ("Holder", "holders", {
        "XX at NAV": "XX at NAV", "XX at the market price": "XX at the market price",
        "XX after half the median spread each way": "XX after half the spread each way",
        "Listed call at mid": "listed call at mid",
        "Listed call, bought at the ask and sold at the bid": "listed call, buy at ask, sell at bid",
        "SPY with dividends": "SPY with dividends"}, None),
    ("Step", "bridge", {
        "Listed call at mid": "listed call at mid", "Strike and expiry": "strike and expiry",
        "Mark of XX against the listed mid": "the mark against the listed mid", "Cash and fee": "cash and fee",
        "Market price against NAV": "market price against NAV", "Half the spread each way": "half the spread each way",
        "XX after spreads": "total: XX after half the spread each way"}, None),
    ("Span", "spans", {**{f"{k} sessions": f"{k} sessions" for k in (5, 10, 20)},
                       "From 10-19 to each later close (after the look)": "every end"}, None)]
# The same two kinds of pins, with the record of the independent audit (audit_v031.json)
PAIRS = ("Consecutive trades", "Weekly", "About 63 sessions")
AUDIT_TABLES = {
    "F12": [("Pairs of trades of the listed call", "slide of the listed call", {
        "Consecutive trades": "Consecutive trades", "Weekly": "Weekly", "Monthly": "Monthly",
        "Consecutive trades, days with 5 or more contracts": "Days with 5 or more contracts",
        "About 63 sessions apart": "About 63 sessions"}, None)],
    "F24": [("Quarter", "error by quarter", {q: q for q in ("2025 Q3", "2025 Q4", "2026 Q1", "2026 Q2", "2026 Q3")}, None)],
    "F25": [("Source", "indices of the models", {m: m for m in ("Observed", "M5", "M6")}, None)],
    "F26": [("Pairs of trades, 2024 to 2026", "slide on equal terms", {p: p for p in PAIRS}, None),
            ("Change of the S&P 500 over 63 sessions", "size of the fall", {
                "A fall of 0 to 10%": "0 to 10%", "A fall of 10% or more": "10% or more",
                "A fall of 20% or more (one episode, spring 2020)": "20% or more"}, None)],
}
MEAN, STEADY, AFTER = "error by quarter", "error, first and last 27 days", "After the freeze (exploratory, mid quotes)"
ETA = "eta: smile, SE, 2009, 2020, July 2020"
AUDIT_PROSE = {
    "F12": [("At the time of each trade, it rises by", ("slide of the listed call", "Consecutive trades", [1, 2]),
             ("slide of the listed call", "Weekly", [1])),
            ("The last trade comes at a median of", "last trade: hours, percent after it"),
            ("the SE of the first listed row is about", ("SE of the closing slide: first, robust", [1, 0])),
            ("The pairs from March to May 2025 give", "spring 2025: slide, SE, pairs", "other pairs: slide, SE"),
            ("At the trade times, the vol was", "vols at the trades", "vols of the first version"),
            ("to 04-07 the S&P fell", "from the high: fall, vol"),
            ("It takes NAV down about", ("NAV fall at 1.0, 0.3, 0", [1]))],
    "F24": [("grew during the test window: from", (MEAN, "2025 Q3", [1]), (MEAN, "2026 Q3", [1])),
            ("With a slide of 0.3 or 0 its RMSE is", ("slide rule RMSE at 1.0, 0.3, 0", [1, 2])),
            ("On the first 27 test days B2's RMSE is", (STEADY, "B2", [0]), (STEADY, "constant", [0]), (STEADY, "B2", [1]),
             (STEADY, "constant", [1])),
            ("On the 18 test days of 2025 the RMSE is", "RMSE in 2025 and 2026"),
            ("In the last quarter before the freeze it was", ("minus", (MEAN, "2026 Q3", [1]))),
            ("(added 2026-12-25), the SE is", "robust SE: F23", "robust SE: constant, low, high"),
            ("the mid quote of the listed call. B2's RMSE is", (MEAN, AFTER, [2, 1, 3])),
            ("at the time of the last trade. It gives", "slope at the trade: test, full, pairs"),
            ("errors that allow for serial correlation, the SE is", "robust SE: slopes, difference"),
            ("which shows the index noise. The smile needs", (ETA, [0, 1])),
            (("| 2009 to 2019 |", 8), (ETA, [2])), (("| 2020 to 2026-10-16 |", 8), (ETA, [3])),
            (("| 2020-07-01 to 2026-10-16 |", 8), (ETA, [4]))],
    "F25": [("SPY loses about 99% and XX's cash wins. This is", "collapse: M5, M6", "beats SPY without it"),
            ("Its slow drift is", "M6 drifts: states, prices"),
            ("the one-year index of M6 is too high on every day, by", "one-year index gap: M6, M5"),
            (("a fall of SPY of 50% or more a probability of", 115), ("fall of 50%: M5, M6, constant", [0, 1]), "fall of 90%: M5, M6",
             ("fall of 50%: M5, M6, constant", [2])),
            ("The strikes run from", "lowest strike: M5, M6")],
    "F26": [("For D5 the median is", "ratio by time left: long, short"),
            ("For a new 3-year strike the model's vol is", "new strike: ratio M5, M6", "new strike: within 10%",
             "new strike: within 20%", "all sessions: within 10%"),
            ("In the first 252 sessions of each life it is", "daily slide with 2.2 years left"),
            ("M5 reacts more than the listed call between trades", "M5 less the call: trades, week", "M5 at 63 sessions"),
            ("M6 reacts less, by", "M6 less: trades, 63 sessions"),
            ("0.77 x VIX1Y moves by", "VIX1Y rule: trades, 63 sessions"),
            ("the slide per 10% fall is", "after the freeze: call, M5, M6"),
            ("From 2026-10-27 to 2026-12-15 the S&P 500 fell", "sell-off: index, call, M5, M6"),
            ("But the NAV of D5 on the start day is", ("peaks: start gap, D5, D6, C, ratios", [0])),
            ("In units of C's start NAV the median peak is", ("peaks: start gap, D5, D6, C, ratios", [1, 2, 3, 4, 5]),
             "touch 2x: D5, D6, C"),
            ("That rise has five falls of", "five falls")],
}
# document: [(golden file, words in the document, golden numbers that follow them)]
AUDIT, B2 = gv.AUDIT, "two factors B2 (primary)"
DOCS = {
    "README.md": [
        (AUDIT, ("From 2026-10-27 to 2026-12-15 the S&P 500 fell", 8), ("sell-off: index, call, M5, M6", [0])),
        ("F27", ("From 2026-10-30 to 2026-12-15, $1 in XX at NAV became", 7), ("holders", "XX at NAV", [0])),
        ("F27", ("and $1 in SPY became", 7), ("holders", "SPY with dividends", [0])),
        ("F27", ("By 2026-12-21, $1 from 2026-10-30 was", 7), ("holders", "XX at NAV", [2])),
        (AUDIT, ("hardly moves on average.** It rises by about", 5), ("slide of the listed call", "Consecutive trades", [1])),
        ("F24", "but its error grew.** The error is", ("accuracy", B2, [0])),
        ("F25", "changes the odds of a buyer.** At the NAV of 2026-10-13,", ("rows", "dynamics M5 (200,000 paths)", [11]),
         ("rows", "constant vol 16.6% (F17; 1M paths)", [11]))],
    "docs/MODELS.md": [
        ("F24", "the model predicts VIX1Y out of sample with an error of", ("indices", "VIX1Y", [0, 1])),
        ("F24", "The model passes the accuracy target with an error of", ("accuracy", B2, [0]),
         ("accuracy", "constant 16.6%", [0]), ("B2 closer, days", [0])),
        ("F24", "The error is not steady. Its mean is", ("accuracy", B2, [1])),
        (AUDIT, "0 in the first quarter of the test window and", (MEAN, "2026 Q3", [1])),
        (AUDIT, "The smile needs an eta of", (ETA, [0, 2, 3, 4])),
        (AUDIT, "the indices that set its state. Its slow drift is", "M6 drifts: states, prices",
         ("one-year index gap: M6, M5", [0])),
        (AUDIT, "and its mean gap is", ("one-year index gap: M6, M5", [1])),
        ("F24", "The two drifts of M5 are", "slow drift", ("B2: drift, SE, eta, rho, RMSE", [0])),
        ("F25", "The slide rule drifts by", ("martingale gap", "slide rule 1 pt", [2])),
        ("F25", "After a fall of 20% or more,", ("crush", "dynamics M5", [9]), ("crush", "dynamics M6", [9])),
        (AUDIT, "the median ratio of the model's vol to 0.77 x VIX1Y is", "new strike: ratio M5, M6", "new strike: within 20%"),
        ("F26", "From day to day it raises it by", ("slide", "D5 dynamics model M5", [0])),
        ("F24", "The frozen text of FC2 says that M5 is", ("minus", ("accuracy", B2, [1]))),
        (AUDIT, "In the last quarter before the freeze it was", ("minus", (MEAN, "2026 Q3", [1])))],
}
VERDICT = {"F23": "MISS", "F24": "PASS"}
WINDOW = 400


def section(finding, text):
    start = text.index(f"**{finding}.")
    end = text.find("\n**F", start + 5)
    end = end if end > 0 else len(text)
    nxt = text.find("\n## ", start)
    return text[start:min(end, nxt) if nxt > 0 else end]


def agrees(shown, golden):
    """True if `shown` (as written, e.g. '0.0195') is `golden` rounded to the decimals of `shown`."""
    s = shown.replace(",", "")
    places = len(s.split(".")[1]) if "." in s else 0
    return abs(float(s) - golden) <= 0.5 * 10.0 ** -places * (1 + 1e-6)


def row_problem(sec, head, label, golden, matched=None):
    """None, or why the row's numbers do not agree with `golden` (the first difference). The table is the one whose
    header starts with `head` and that has the row. `matched`, if given, receives the numbers as the text shows them."""
    hits = []
    for block in re.findall(r"(?:^\|.*\n?)+", sec, re.M):
        lines = [[c.strip() for c in line.strip().strip("|").split("|")] for line in block.strip().splitlines()]
        if lines[0][0] == head:
            hits += [cells for cells in lines[2:] if cells[0] == label]
    if len(hits) != 1:
        return f"{len(hits)} rows named {label!r} under {head!r} (one expected)"
    shown = gv.NUMBER.findall(" | ".join(hits[0][1:]))
    if len(shown) != len(golden):
        return f"{label}: {len(shown)} numbers in the text, {len(golden)} in the golden file"
    if matched is not None:
        matched += shown
    wrong = [(s, g) for s, g in zip(shown, golden) if not agrees(s, g)]
    return f"{label}: the text shows {wrong[0][0]}, the golden file has {wrong[0][1]}" if wrong else None


def prose_problem(sec, words, golden, matched=None):
    """None, or why the golden numbers do not follow `words` in order. `words` may be (words, characters after them).
    `matched` as in row_problem."""
    words, window = (words[0], len(words[0]) + words[1]) if isinstance(words, tuple) else (words, WINDOW)
    blocks = [" ".join(b.split()) for b in re.split(r"\n\s*\n|\n(?=\s*(?:-|\d+\.) )", sec)]
    hits = [b[m.start():m.start() + window] for b in blocks for m in re.finditer(re.escape(words), b, re.I)]
    if len(hits) != 1:
        return f"{len(hits)} places with the words {words!r} (one expected)"
    shown = iter(gv.NUMBER.findall(hits[0][len(words):]))
    for g in golden:
        hit = next((s for s in shown if agrees(s, g)), None)
        if hit is None:
            return f"after {words!r}: {g} is missing or out of order"
        if matched is not None:
            matched.append(hit)
    return None


def values(record, ref):
    """The golden numbers a prose pin names."""
    if isinstance(ref, str):
        v = record["numbers"][ref]
        return list(v) if isinstance(v, list) else [v]
    if ref[0] == "minus":                                      # the text gives a fall or a shortfall without its sign
        return [-v for v in values(record, ref[1])]
    if len(ref) == 2:
        return [values(record, ref[0])[i] for i in ref[1]]
    return [record["tables"][ref[0]][ref[1]][i] for i in ref[2]]


def pins(record, tables, prose):
    """(name, test function, golden numbers) for every pin of these tables and sentences."""
    out = []
    for head, table, labels, columns in tables:
        for label, key in labels.items():
            nums = record["tables"][table][key]
            nums = nums if columns is None else [nums[i] for i in columns]
            out.append((label, lambda sec, g, m=None, h=head, n=label: row_problem(sec, h, n, g, m), nums))
    for words, *refs in prose:
        nums = [v for r in refs for v in values(record, r)]
        out.append((words, lambda sec, g, m=None, w=words: prose_problem(sec, w, g, m), nums))
    return out


def compare(title, sec, todo):
    """Two checks: every pin agrees with the text, and every pin fails when one of its golden numbers moves."""
    problems = [p for _, test, nums in todo if (p := test(sec, nums))]
    count = sum(len(nums) for _, _, nums in todo)
    check(f"{title}: {count} numbers agree with the golden file ({len(todo)} pins)", not problems, "; ".join(problems))
    loose = []
    for name, test, nums in todo:
        shown = []
        if test(sec, nums, shown) is not None:
            continue                                          # reported above
        for i, s in enumerate(shown):
            unit = 10.0 ** -(len(s.split(".")[1]) if "." in s else 0)
            for step in (3 * unit, -3 * unit):
                moved = list(nums)
                moved[i] += step
                if test(sec, moved) is None:
                    loose.append((name, nums[i], moved[i]))
    check(f"{title}: every pin fails when its golden number moves", not loose, loose)


for finding in gv.STUDY:
    path = gv.GOLDEN / f"{finding}.json"
    if not path.is_file():
        check(f"{finding}: results/golden/{path.name} exists", False, "run scripts/golden_vol.py")
        continue
    record = json.loads(path.read_bytes())
    prints = {n: json.loads((gv.MANIFESTS / n).read_bytes())["output"]["sha256"] if (gv.MANIFESTS / n).is_file() else None
              for n in record["manifests"]}
    check(f"{finding}: the golden file names run manifests with its output's fingerprint {record['output_sha256'][:10]}",
          prints and set(prints.values()) == {record["output_sha256"]}, prints)
    sec = section(finding, TEXT)
    compare(f"{finding}, FINDINGS.md", sec, pins(record, TABLES[finding], PROSE[finding]))
    if finding in VERDICT:
        check(f"{finding}: the verdict in the text is the study's ({record['verdict']})",
              f"The verdict is {record['verdict']}." in " ".join(sec.split()) and record["verdict"] == VERDICT[finding])

GOLD = {f: json.loads((gv.GOLDEN / f"{f}.json").read_bytes()) for f in (*gv.STUDY, AUDIT)}
for finding in AUDIT_TABLES:
    compare(f"{finding}, FINDINGS.md, the audit's numbers", section(finding, TEXT),
            pins(GOLD[AUDIT], AUDIT_TABLES[finding], AUDIT_PROSE[finding]))
for name, todo in DOCS.items():
    compare(name, (ROOT / name).read_text(encoding="utf-8").replace("\r\n", "\n"),
            [p for source, *pin in todo for p in pins(GOLD[source], [], [pin])])

# The tools themselves
check("rounding: 0.0195 agrees with 0.01948, 0.0194 does not; -0.38 agrees with -0.375; 2,587 with 2587",
      agrees("0.0195", 0.01948) and not agrees("0.0194", 0.01948) and agrees("-0.38", -0.375) and agrees("2,587", 2587.0))
check("numbers in a text: a range is two positive numbers, a name such as VIX3M gives none",
      gv.numbers("VIX3M 5-95%: -0.70 to +1.61, 1,707 days") == [5, 95, -0.7, 1.61, 1707])
sample = "| Marking | A |\n|---|---|\n| X | 1.25 |\n\nThe slope is 0.71 (SE 0.18).\n"
check("a wrong digit in a table row, a missing row and a stale number in a sentence are each reported",
      row_problem(sample, "Marking", "X", [1.25]) is None and "shows 1.25" in row_problem(sample, "Marking", "X", [1.35])
      and "0 rows" in row_problem(sample, "Marking", "Y", [1.0]) and prose_problem(sample, "the slope is", [0.71, 0.18]) is None
      and "0.95 is missing" in prose_problem(sample, "the slope is", [0.95])
      and "0 places" in prose_problem(sample, "no such words", [0.71]))
raises("an output that no manifest describes is refused", lambda: gv.build("F23", "a made-up output\n"), "not a published run")
