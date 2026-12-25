"""The fits' error report: standard errors, the correlation of the estimates and the RMSE (volmodel.calibrate), and the
one-factor daily variance on a noisy day (volmodel.termstructure.states), each against a route that shares no formula
with the code.

Why (audit of v0.3.1, S6-8 to S6-11): a wrong gradient for rho, every other standard error doubled, an RMSE scaled by
the noise sd twice, and day weights without their 1 / vol^2 part all passed the suite: the tests asked only for finite
numbers, for fits with a residual of 0, and for a day that fits the model exactly, where weights cannot matter.

Judges (tolerances fixed 2026-12-25, before the first run):
1. Standard errors. The code differentiates on the free scale (logarithms, atanh of rho) and applies the chain rule.
   Here the vols are differentiated directly in theta, eta, rho, ... (central differences), with vols from the
   Lewis-Lipton integral pricer and scipy's root finder on Black's formula written out here (the fit uses COS prices).
   cov = (J^T J)^{-1}, J = d vol / d parameter / sd. Equal to the fit's standard errors within 1e-4 relative and to its
   correlations within 1e-4, for the three fits: quotes of one day, many days with one factor, many days with two.
2. The RMSE. Every quoted vol is the model's plus or minus 0.4 vol points, in turn, and the fit's stated noise sd is
   another number (1 point; 0.7 points in the one-day fit). The truth has an RMSE of exactly 0.4 points, so a
   least-squares fit has at most that; with these few free parameters it keeps at least 85% of it. The RMSE also
   equals the one computed here from the fitted model (1e-8).
3. The day's variance: on a day with 1 point of noise the closed form equals the minimum that scipy's bounded search
   finds for the weighted sum written out here (1e-9), and the optimum without the 1 / vol^2 weights is 1e-4 away or
   more, so the test can see the weights.
"""
import math

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from scipy.special import ndtr

from _harness import check

from definedtarget.volmodel import calibrate, pricers, termstructure as ts
from definedtarget.volmodel.heston import DoubleHeston, Heston

NOISE = 0.004


def black_vol(price, F, K, T):
    """The vol at which Black's (undiscounted) call formula gives `price`."""
    def gap(s):
        d = math.log(F / K) / (s * math.sqrt(T)) + 0.5 * s * math.sqrt(T)
        return F * ndtr(d) - K * ndtr(d - s * math.sqrt(T)) - price
    return brentq(gap, 1e-3, 3.0, xtol=1e-14, rtol=1e-14)


def own_vols(model, F, K, T):
    return np.array([black_vol(p, F, k, T) for p, k in zip(pricers.integral_prices(model, F, K, T), K)])


def own_errors(vols_of, x, sd):
    """(standard errors, correlations) from central differences of vols_of(x) in the parameters themselves."""
    J = np.empty((vols_of(x).size, len(x)))
    for j in range(len(x)):
        h = 1e-4 * abs(x[j])
        up, dn = list(x), list(x)
        up[j] += h
        dn[j] -= h
        J[:, j] = (vols_of(up) - vols_of(dn)) / (2 * h) / sd
    cov = np.linalg.inv(J.T @ J)
    se = np.sqrt(np.diag(cov))
    return se, cov / np.outer(se, se)


def judge(label, fit, names, order, vols_of, market, sd):
    """Judges 1 and 2 for one fit: names = the free parameters, order = the code's parameter order."""
    model = fit.model
    x = [getattr(model.f2 if p == "theta2" else model.f1, "theta" if p == "theta2" else p)
         if isinstance(model, DoubleHeston) else getattr(model, p) for p in names]
    se, corr = own_errors(vols_of, x, sd)
    got = np.array([fit.se[p] for p in names])
    check(f"{label}: the standard errors equal those from direct derivatives, 1e-4 relative "
          f"({', '.join(f'{p} {s:.4g}' for p, s in zip(names, se))})", np.max(np.abs(got / se - 1)) < 1e-4, got / se)
    pos = [order.index(p) for p in names]
    check(f"{label}: so do the correlations of the estimates (1e-4)",
          np.max(np.abs(fit.corr[np.ix_(pos, pos)] - corr)) < 1e-4, fit.corr[np.ix_(pos, pos)] - corr)
    own = float(np.sqrt(np.mean((vols_of(x) - market) ** 2)))
    check(f"{label}: with 0.4 points of noise planted the RMSE is {100 * fit.rmse:.3f} vol points (85% to 100% of 0.4), "
          "and equals the one computed here (1e-8)",
          fit.converged and 0.85 * NOISE < fit.rmse <= NOISE * (1 + 1e-9) and abs(fit.rmse - own) < 1e-8,
          (fit.rmse, own))


TRUE = Heston(0.0174, 0.0354, 1.3253, 0.3877, -0.7165)                        # Gatheral (2006) Table 3.2
rng = np.random.default_rng(31)

# One day's quotes: the VIX family and options, all five parameters free.
F0, SD0 = 7700.0, 0.007
tenors = [9 / 365, 30 / 365, 93 / 365, 184 / 365, 366 / 365]
# (first run, 2026-12-25: strikes to 11,000 at 0.4 years gave a gap of 4e-4. A call there is worth 4e-8 of the forward,
#  so its vol carries a rounding error of 3e-10, and the fit's step of 1e-6 turns that into 3e-4 of the derivative. No
#  such call trades. The strikes at 0.4 years now stop at 9,000; the tolerance stays.)
opts = [(T, F0, np.arange(6000.0, top + 1.0, 500.0)) for T, top in ((0.4, 9000.0), (1.2, 11000.0), (3.2, 11000.0))]


def day_vols(x):
    m = Heston(*x)
    idx = [math.sqrt(m.theta + (m.v0 - m.theta) * (1 - math.exp(-m.kappa * t)) / (m.kappa * t)) for t in tenors]
    return np.concatenate([idx] + [own_vols(m, F, K, T) for T, F, K in opts])


exact = day_vols([getattr(TRUE, p) for p in calibrate.PARAMS])
market = exact + NOISE * np.where(np.arange(exact.size) % 2 == 0, 1.0, -1.0)
quotes = calibrate.Quotes(T=tenors + [T for T, _, K in opts for _ in K], F=[1.0] * 5 + [F for _, F, K in opts for _ in K],
                          K=[math.nan] * 5 + [k for _, _, K in opts for k in K], vol=market, sd=np.full(market.size, SD0))
judge("one day, five parameters", calibrate.fit_heston(quotes, TRUE), calibrate.PARAMS, calibrate.PARAMS, day_vols,
      market, SD0)

# Many days, one factor: each day has its own variance; kappa fixed.
days = [(0.0174 * math.exp(rng.normal(0, 0.4)), 7600.0 + 20 * i, 3.5 - 0.1 * i,
         np.array([7000.0, 8000.0, 10000.0, 12000.0])) for i in range(10)]


def one_vols(x):
    return np.concatenate([own_vols(Heston(v, x[0], TRUE.kappa, x[1], x[2]), F, K, T) for v, F, T, K in days])


exact = one_vols([TRUE.theta, TRUE.eta, TRUE.rho])
market = exact + NOISE * np.where(np.arange(exact.size) % 2 == 0, 1.0, -1.0)
fit = calibrate.fit_heston_days([calibrate.Day(v=v, F=F, T=T, K=K, iv=market[4 * i:4 * i + 4])
                                 for i, (v, F, T, K) in enumerate(days)], TRUE)
judge("many days, one factor (F23's fit)", fit, ("theta", "eta", "rho"), calibrate.PARAMS, one_vols, market, 0.01)

# Many days, two factors with one eta and one rho.
KAPPAS, THETA1 = (6.0, 0.4), 0.012
days2 = [(0.012 * math.exp(rng.normal(0, 0.5)), 0.026 * math.exp(rng.normal(0, 0.3)), F, T, K) for _, F, T, K in days]


def two_vols(x):
    return np.concatenate([own_vols(DoubleHeston(Heston(v1, THETA1, KAPPAS[0], x[1], x[2]),
                                                 Heston(v2, x[0], KAPPAS[1], x[1], x[2])), F, K, T)
                           for v1, v2, F, T, K in days2])


exact = two_vols([0.030, 0.8, -0.8])
market = exact + NOISE * np.where(np.arange(exact.size) % 2 == 0, 1.0, -1.0)
start = DoubleHeston(Heston(0.01, THETA1, KAPPAS[0], 0.7, -0.75), Heston(0.02, 0.035, KAPPAS[1], 0.7, -0.75))
fit = calibrate.fit_double_days([calibrate.Day2(v1=v1, v2=v2, F=F, T=T, K=K, iv=market[4 * i:4 * i + 4])
                                 for i, (v1, v2, F, T, K) in enumerate(days2)], start)
judge("many days, two factors (F24's fit)", fit, ("theta2", "eta", "rho"), calibrate.TWO_PARAMS, two_vols, market, 0.01)

# 3. One day's variance with noise in the indices.
KAPPA, THETA, SD = 1.5, 0.035, np.array([0.005, 0.005, 0.004, 0.006])
TEN = np.array([30, 93, 184, 366]) / 365.0
share = np.array([(1 - math.exp(-KAPPA * t)) / (KAPPA * t) for t in TEN])     # b of the rate a + b v
worst, blind = 0.0, math.inf
for v_day in (0.006, 0.012, 0.05):
    vol = np.sqrt(THETA * (1 - share) + share * v_day) + 0.01 * np.array([1.0, -1.0, 1.0, -1.0])
    best = {}
    for label, noise in (("weighted", 2 * vol * SD), ("unweighted", 2 * SD)):   # sd of vol^2: 2 vol sd
        best[label] = minimize_scalar(lambda v: float((((THETA * (1 - share) + share * v - vol ** 2) / noise) ** 2).sum()),
                                      bounds=(0.0, 0.2), method="bounded", options={"xatol": 1e-13}).x
    worst = max(worst, abs(ts.states(KAPPA, THETA, TEN, vol[None, :], SD)[0] - best["weighted"]))
    blind = min(blind, abs(best["weighted"] - best["unweighted"]))
check(f"a noisy day's variance equals a numerical search for the weighted optimum (worst gap {worst:.1e}, below 1e-9)",
      worst < 1e-9, worst)
check(f"... and the optimum without the 1 / vol^2 weights is far from it ({blind:.1e}): the test sees the weights",
      blind > 1e-4, blind)
