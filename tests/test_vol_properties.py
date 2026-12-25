"""Properties that every call price of the volatility model must have, for one and two factors, checked on random models
and states: the two pricers, the price tables and the implied vols (the engine standard asks for property tests: no
NaN, monotone, scale invariant).

Judges (tolerances fixed 2026-12-25, before the first run). 30 random models of each kind (seeded draws over v 0 to
0.36, theta 0.005 to 0.16, kappa 0.05 to 8, eta 0.1 to 2.5, rho -0.95 to 0.3; Feller's condition is mostly broken, as
in the fits), each at a random maturity from 1 week to 10 years, 13 strikes within 4 standard deviations of the money:
1. No NaN or infinity: COS prices, integral prices, their puts, implied vols (NaN is allowed only where the call's
   time value is below 1e-10 of the forward), variance-swap rates; the same with a starting variance of exactly 0.
2. The call rises with the forward, and by no more than the forward does (a delta between 0 and 1).
3. The call rises with the starting variance of each factor (a call's payoff is convex; Romano and Touzi 1997).
4. Scale: F and K times 1000 or 0.001 give the price times the same factor (1e-12 of F); df multiplies the price.
5. Call minus put is DF (F - K) (1e-11 of F).
6. The variance-swap rate rises with each starting variance and with each long-run level.
7. The price tables: finite, between the intrinsic value and the forward, rising with the forward and with each
   variance, over 20,000 random states inside the grid, for one factor and for two.
"""
import math

import numpy as np

from _harness import check

from definedtarget.volmodel import black, pricers, pricetable
from definedtarget.volmodel.heston import DoubleHeston, Heston

# pricers.chernoff_range tries a grid of moments and drops those that are not finite; one may sit exactly on a pole
old_errors = np.seterr(divide="ignore", invalid="ignore")
rng = np.random.default_rng(20261225)
N = 30


def draw():
    return Heston(float(rng.uniform(0, 0.6) ** 2), float(rng.uniform(0.07, 0.4) ** 2),
                  float(np.exp(rng.uniform(math.log(0.05), math.log(8.0)))), float(rng.uniform(0.1, 2.5)),
                  float(rng.uniform(-0.95, 0.3)))


def with_v(m, dv, factor=None):
    """The model with dv added to the starting variance (of factor 1 or 2 of a two-factor model)."""
    if isinstance(m, Heston):
        return Heston(m.v0 + dv, m.theta, m.kappa, m.eta, m.rho)
    f = [m.f1, m.f2]
    f[factor] = with_v(f[factor], dv)
    return DoubleHeston(*f)


for kind in ("one factor", "two factors"):
    models = [draw() if kind == "one factor" else DoubleHeston(draw(), draw()) for _ in range(N)]
    models[0] = with_v(models[0], -models[0].v0) if kind == "one factor" else DoubleHeston(
        with_v(models[0].f1, -models[0].f1.v0), with_v(models[0].f2, -models[0].f2.v0))        # variance exactly 0
    factors = (None,) if kind == "one factor" else (0, 1)
    bad = {k: [] for k in ("nan", "iv", "forward", "variance", "scale", "parity", "swap")}
    for i, m in enumerate(models):
        T = float(np.exp(rng.uniform(math.log(7 / 365), math.log(10.0))))
        w = math.sqrt(max(m.expected_variance(T), 1e-6))
        K = 100.0 * np.exp(np.linspace(-4 * w, 4 * w, 13) - 0.5 * w * w)
        call = pricers.cos_prices(m, 100.0, K, T)
        put = pricers.cos_prices(m, 100.0, K, T, kind="put")
        both = [call, put, pricers.integral_prices(m, 100.0, K, T), pricers.integral_prices(m, 100.0, K, T, kind="put")]
        if not all(np.all(np.isfinite(x)) for x in both):
            bad["nan"].append((i, m, T))
        iv = black.implied_vols(call, 100.0, K, T)
        worth = call - np.maximum(100.0 - K, 0.0) > 1e-8
        if not np.all(np.isfinite(iv[worth]) & (iv[worth] > 0)):
            bad["iv"].append((i, m, T))
        up = pricers.cos_prices(m, 101.0, K, T)
        if np.any(up - call < -1e-10) or np.any(up - call > 1.0 + 1e-10):
            bad["forward"].append((i, float((up - call).min()), float((up - call).max())))
        inside = np.abs(np.log(K / 100.0)) < w                       # near the money the rise must be clear, not rounding
        for f in factors:
            rise = pricers.cos_prices(with_v(m, 0.01, f), 100.0, K, T) - call
            if np.any(rise < -1e-10) or np.any(rise[inside] <= 1e-8):
                bad["variance"].append((i, f, float(rise.min()), float(rise[inside].min())))
            if not with_v(m, 0.01, f).variance_swap_rate(T) > m.variance_swap_rate(T):
                bad["swap"].append((i, f))
        for c in (1000.0, 0.001):
            gap = np.max(np.abs(pricers.cos_prices(m, 100.0 * c, c * K, T, df=0.9) / c - 0.9 * call)) / 100.0
            if gap > 1e-12:
                bad["scale"].append((i, c, float(gap)))
        gap = float(np.max(np.abs(call - put - (100.0 - K)) / 100.0))
        if gap > 1e-11 * max(1.0, float(K.max()) / 100.0):
            bad["parity"].append((i, gap))
        first = m if kind == "one factor" else m.f1
        higher = Heston(first.v0, first.theta + 0.01, first.kappa, first.eta, first.rho)
        higher = higher if kind == "one factor" else DoubleHeston(higher, m.f2)
        if not (math.isfinite(m.variance_swap_rate(T)) and higher.variance_swap_rate(T) > m.variance_swap_rate(T)):
            bad["swap"].append((i, "theta"))
    for key, words in (("nan", "every call and put is finite, by COS and by the integral"),
                       ("iv", "every call worth more than its intrinsic value has an implied vol"),
                       ("forward", "the call rises with the forward, and by no more than the forward"),
                       ("variance", "the call rises with each starting variance"),
                       ("scale", "F and K times 1000 or 0.001 scale the price (1e-12 of F)"),
                       ("parity", "call minus put is F minus K (1e-11 of the larger)"),
                       ("swap", "the variance-swap rate is finite and rises with v0 and theta")):
        check(f"{kind}, {N} random models: {words}", not bad[key], bad[key][:3])

# 7. The price tables, with the FC2-like parameters of F24 (rounded).
ONE = Heston(0.02, 0.035, 1.3, 0.8, -0.75)
TWO = DoubleHeston(Heston(0.02, 0.026, 5.1, 1.31, -0.78), Heston(0.02, 0.0195 / 1e-6, 1e-6, 1.31, -0.78))
n = 20_000
k, a, b = rng.uniform(-2.5, 2.5, n), rng.uniform(0, 1.2, n) ** 2, rng.uniform(0, 1.2, n) ** 2
for tau in (0.25, 2.2):
    one = pricetable.build(ONE, tau, nk=241, ns=41)
    two = pricetable.build_two(TWO, tau, nk=241, ns=(31, 31))
    # moving the forward by 1% moves k by -ln(1.01), and the price per unit of the OLD forward is 1.01 c
    for label, price in (("one factor", lambda k_, a_, b_: pricetable.calls(one, k_, a_)),
                         ("two factors", lambda k_, a_, b_: pricetable.calls_two(two, k_, a_, b_))):
        c = price(k, a, b)
        up = 1.01 * price(k - math.log(1.01), a, b) - c
        more = [price(k, (np.sqrt(a) + 0.05) ** 2, b) - c]
        if label == "two factors":
            more.append(price(k, a, (np.sqrt(b) + 0.05) ** 2) - c)
        intrinsic = np.maximum(1.0 - np.exp(k), 0.0)
        check(f"the {label} table at {tau:.2f} years: finite, between the intrinsic value and the forward (1e-9)",
              np.all(np.isfinite(c)) and np.all(c >= intrinsic - 1e-9) and np.all(c <= 1.0 + 1e-9),
              (float((c - intrinsic).min()), float(c.max())))
        check("... it rises with the forward by at most the forward's move, and with each variance (1e-7)",
              np.all(up > -1e-7) and np.all(up < 0.01 + 1e-7) and all(np.all(x > -1e-7) for x in more),
              (float(up.min()), float(up.max()), [float(x.min()) for x in more]))
np.seterr(**old_errors)                                    # the serial runner shares this process with later files
