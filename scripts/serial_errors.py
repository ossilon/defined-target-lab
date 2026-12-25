#!/usr/bin/env python3
"""Standard errors that allow for serial correlation, and how often their intervals hold the truth.  From target_funds/:

    py -I scripts\\serial_errors.py              (no data needed; a few seconds)

Plain words
- Findings F12, F24 and F26 quote standard errors for days or pairs that are not independent. They use the estimator of
  Newey and West (1987): it adds the covariance of neighbors up to a chosen lag, with weights that fall to 0.
- `mean_error` gives the error of a mean. `slope_error` gives the slope of a regression line and its error.
- The estimator needs a long sample. The findings have 36 weeks, 54 days or 97 pairs. So this script makes series with a
  known truth and counts how often "estimate plus or minus 1.96 standard errors" holds it. An honest 95% interval
  does so in 95 of 100 cases.
- The made-up series is AR(1): each value is phi times the last value plus a new shock. For the slope, the shocks of the
  line and its x values both have this form. phi = 0.94 is the correlation from one test day to the next in F24.
- The last row makes pairs that overlap: the change over 63 sessions, read on 216 neighboring days, as in F12.

Method: 20,000 series for each row, all in one numpy array (no loop over series).
"""
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
SERIES, SEED, Z = 20_000, 20261225, 1.96
SIZES, PHIS, LAGS = (36, 54, 97), (0.0, 0.5, 0.8, 0.94), (0, 5, 10, 20)
OVERLAP_N, OVERLAP_SPAN, OVERLAP_LAG = 216, 63, 40                      # F12's pairs about 63 sessions apart


def _long_run(u, lag):
    """Newey-West sum over the last axis: u.u + 2 sum_k (1 - k / (lag + 1)) u[k:].u[:-k], for k up to lag."""
    total = np.einsum("...i,...i->...", u, u)
    for k in range(1, lag + 1):
        total = total + 2.0 * (1.0 - k / (lag + 1)) * np.einsum("...i,...i->...", u[..., k:], u[..., :-k])
    return total


def mean_error(d, lag):
    """(mean, its Newey-West standard error) over the last axis of d. lag 0 treats the values as independent."""
    d = np.asarray(d, dtype=float)
    m = d.mean(-1)
    return m, np.sqrt(np.maximum(_long_run(d - m[..., None], lag), 0.0)) / d.shape[-1]


def slope_error(x, y, lag):
    """(slope of y on x with an intercept, its Newey-West standard error) over the last axis."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    xm, ym = x - x.mean(-1, keepdims=True), y - y.mean(-1, keepdims=True)
    sxx = np.einsum("...i,...i->...", xm, xm)
    b = np.einsum("...i,...i->...", xm, ym) / sxx
    return b, np.sqrt(np.maximum(_long_run(xm * (ym - b[..., None] * xm), lag), 0.0)) / sxx


def ar1(rng, count, n, phi):
    """count series of n values with variance 1 and correlation phi between neighbors."""
    z = rng.standard_normal((count, n))
    out = np.empty_like(z)
    out[:, 0] = z[:, 0]
    for i in range(1, n):
        out[:, i] = phi * out[:, i - 1] + np.sqrt(1.0 - phi * phi) * z[:, i]
    return out


def overlapping(rng, count, n, span):
    """count series of n values: the sum of `span` independent steps, moved forward by one step each time."""
    c = np.cumsum(rng.standard_normal((count, n + span)), axis=1)
    return (c[:, span:] - c[:, :-span]) / np.sqrt(span)


def coverage(estimate, error, truth=0.0):
    """(share of the intervals of 1.96 errors that hold the truth, typical error / true standard deviation)."""
    return float(np.mean(np.abs(estimate - truth) <= Z * error)), float(np.mean(error) / np.std(estimate))


def table(sizes=SIZES, phis=PHIS, lags=LAGS, count=SERIES):
    """{(kind, n, phi, lag): (coverage, typical error / true)}; kind is "mean" or "slope"."""
    out = {}
    for n in sizes:
        for phi in phis:
            rng = np.random.default_rng([SEED, n, int(100 * phi)])
            u, x = ar1(rng, count, n, phi), ar1(rng, count, n, phi)
            for lag in lags:
                out["mean", n, phi, lag] = coverage(*mean_error(u, lag))
                out["slope", n, phi, lag] = coverage(*slope_error(x, u, lag))
    return out


def overlap_row(count=SERIES, n=OVERLAP_N, span=OVERLAP_SPAN, lag=OVERLAP_LAG):
    rng = np.random.default_rng([SEED, n, span])
    x, u = overlapping(rng, count, n, span), overlapping(rng, count, n, span)
    return coverage(*slope_error(x, u, lag))


def report():
    print(f"Coverage of 'estimate +/- {Z} standard errors' on {SERIES:,} made-up series for each row (an honest interval: "
          "95%); in brackets the typical error divided by the true one")
    got = table()
    for kind, words in (("mean", "The error of a mean"), ("slope", "The error of a slope")):
        print(f"\n== {words} ==\n| values | phi | " + " | ".join("independent" if k == 0 else f"lag {k}" for k in LAGS)
              + " |\n|---|---|" + "---|" * len(LAGS))
        for n in SIZES:
            for phi in PHIS:
                cells = (got[kind, n, phi, k] for k in LAGS)
                print(f"| {n} | {phi} | " + " | ".join(f"{100 * c:.1f}% ({r:.2f})" for c, r in cells) + " |")
    c, r = overlap_row()
    print(f"\nSlope on {OVERLAP_N} overlapping pairs of {OVERLAP_SPAN} sessions, lag {OVERLAP_LAG}: {100 * c:.1f}% ({r:.2f})")


def main():
    t0 = time.perf_counter()
    sys.path.insert(0, str(REPO))
    from definedtarget.montecarlo import manifest
    with manifest.run("serial_errors", sys.argv[1:], REPO / "results" / "manifests", REPO, ("scripts/serial_errors.py",),
                      seeds=[SEED], settings={"series": SERIES, "z": Z}) as run:
        report()
    print(f"\nrun time {time.perf_counter() - t0:.1f} s; run manifest: results/manifests/{run['path'].name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
