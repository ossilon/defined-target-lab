"""scripts/serial_errors.py: are the standard errors those of Newey and West, and is the measured coverage right?

Judges: (1) the same errors from the full matrix of weights, the slow textbook form, on random series; (2) the exact
variance of the mean of an AR(1) series; (3) for independent values, the exact coverage from Student's t; (4) the
correlation of overlapping changes; (5) the numbers that FINDINGS.md quotes.
"""
import math
import re
import sys

import numpy as np
from scipy.stats import t as student

from _harness import ROOT, check

sys.path.insert(0, str(ROOT / "scripts"))
import serial_errors as se  # noqa: E402

rng = np.random.default_rng(3)
worst = 0.0
for n, lag in ((12, 0), (36, 5), (54, 10), (97, 20), (30, 29)):
    x, y = rng.standard_normal((2, 4, n)).cumsum(-1)
    gap = np.abs(np.subtract.outer(np.arange(n), np.arange(n)))
    W = np.maximum(0.0, 1.0 - gap / (lag + 1))                          # Bartlett weights for every pair of values
    m, e = se.mean_error(y, lag)
    b, eb = se.slope_error(x, y, lag)
    for j in range(4):
        X = np.column_stack((x[j], np.ones(n)))
        inv = np.linalg.inv(X.T @ X)
        beta = inv @ X.T @ y[j]
        U = X * (y[j] - X @ beta)[:, None]
        want = [y[j].mean(), math.sqrt((y[j] - y[j].mean()) @ W @ (y[j] - y[j].mean())) / n, beta[0],
                math.sqrt((inv @ (U.T @ W @ U) @ inv)[0, 0])]
        worst = max(worst, *(abs(a - w) / max(abs(w), 1e-3) for a, w in zip((m[j], e[j], b[j], eb[j]), want)))
check(f"the errors of a mean and of a slope equal the full-matrix form (largest relative gap {worst:.0e})", worst < 1e-9)

for n, phi in ((36, 0.5), (54, 0.94), (97, 0.8)):
    d = se.ar1(np.random.default_rng(5), 40_000, n, phi)
    k = np.arange(1, n)
    exact = math.sqrt((1 + 2 * np.sum((1 - k / n) * phi ** k)) / n)
    got = float(np.std(d.mean(-1)))
    check(f"AR(1), n = {n}, phi = {phi}: the mean has its exact standard deviation {exact:.3f} (measured {got:.3f})",
          abs(got / exact - 1) < 4 / math.sqrt(2 * 40_000), got)
o = se.overlapping(np.random.default_rng(6), 20_000, 100, 63)
r = float(np.mean(o[:, 0] * o[:, 21]))
check(f"overlapping changes: variance 1, and a correlation of 1 - 21/63 at 21 sessions (measured {r:.3f})",
      abs(r - 2 / 3) < 0.03 and abs(float(np.var(o)) - 1) < 0.03, r)

got = se.table()
for n in se.SIZES:
    exact = 1 - 2 * student.sf(se.Z * math.sqrt((n - 1) / n), n - 1)
    c = got["mean", n, 0.0, 0][0]
    check(f"independent values, n = {n}, lag 0: coverage {c:.3f} against {exact:.3f} from Student's t",
          abs(c - exact) < 4 * math.sqrt(exact * (1 - exact) / se.SERIES), c)
check("with a correlation of 0.94, no lag brings the coverage of a mean above 65% at these sizes",
      max(got["mean", n, 0.94, k][0] for n in se.SIZES for k in se.LAGS) < 0.65)

# The numbers in FINDINGS.md: (words before the number, number of the script, its scale)
text = " ".join((ROOT / "FINDINGS.md").read_text(encoding="utf-8").split())
over = se.overlap_row()
for words, value in (
        ("independent pairs (about the weekly row) it does so", 100 * got["slope", 97, 0.0, 5][0]),
        ("as in the last row, it does so", 100 * over[0]),
        ("(lag 10) holds the truth", 100 * got["mean", 54, 0.94, 10][0]),
        ("The error is", got["mean", 54, 0.94, 10][1]),
        ("For a slope the share is", 100 * got["slope", 54, 0.94, 10][0]),
        ("an error that treats them as independent it is", 100 * got["mean", 36, 0.94, 0][0])):
    hits = re.findall(re.escape(words) + r" ([\d.]+\d)", text)
    unit = 10.0 ** -(len(hits[0].split(".")[1]) if hits and "." in hits[0] else 0)
    check(f"FINDINGS.md: '{words}' gives {value:.2f}", len(hits) == 1 and abs(float(hits[0]) - value) <= 0.5 * unit + 1e-9,
          hits)
check("FINDINGS.md says 'about half' for the overlapping pairs", 0.4 < over[1] < 0.6 and "about half of the true one" in text,
      over)
