"""XX along two-factor paths: the index and its variance move together, and XX is marked at the model's own price.

Plain words
- SPY and the two variance factors follow volmodel.stochvol.simulate_two (QE with the martingale correction) on the
  real trading calendar. Each session the fund share is repriced with the same model: every option leg at the price
  that the model gives for that session's index level and variances, from a stack of two-factor price tables
  (volmodel.pricetable, interpolated in the remaining maturity). So the mark and the paths come from one model, and
  the discounted mark of an option averages to today's price (the martingale identity) by construction. The slide
  rule of xxpaths does not have this property (FINDINGS F17).
- Measures per path are those of xxpaths.simulate (without effective leverage): NAV at the end and at checkpoints, the
  highest and lowest NAV, the largest NAV drawdown, the longest spell below a previous high, the sessions below the
  starting NAV, the first session at 2x, 5x and 10x, and the ETF's own end. Also, at the checkpoints, the model's
  implied vol at the first leg's strike (the vol XX's option carries in that state).
- The last days: below the stack's first table (7 days to expiry in the studies), the legs are marked by Black-76 at
  the instantaneous vol sqrt(v1 + v2), the short-maturity limit of the model's implied vol. A table at one day does
  not converge: with a variance near 0 and one day left, the density of the log price is so sharp that its
  characteristic function decays only exponentially, and COS needed more than 131,072 terms (first trial run of
  scripts/xx_dynamics_study.py, 2026-10-23, at M6's eta of 2.48). This touches the last 4 or 5 sessions of a life.
- Paths go in chunks: each chunk is simulated in full, then marked session by session. The draws are addressed by
  path, so the result does not depend on the chunk size.
- This module is the XX layer of the volatility model. FC1's models use xxpaths, not this module; FC2 uses fc2.
Judged in tests/test_xxdynamics.py.
"""
import math

import numba
import numpy as np

from . import sim
from .volmodel import black, pricers, pricetable, stochvol
from .volmodel.heston import DoubleHeston

MULTIPLES = (2.0, 5.0, 10.0)


@numba.njit(parallel=True, cache=True)
def _measures(nav, nav0, mult, check, nav_end, nav_max, nav_min, nav_mdd, under_longest, below_start, first_mult,
              at_check):
    """The path measures of xxpaths._xx, from a matrix of session NAVs (paths x sessions) and the starting NAV."""
    n, m = nav.shape
    for i in numba.prange(n):
        hi, lo, worst = nav0, nav0, 0.0
        spell, longest, below = 0, 0, 0
        for j in range(mult.size):
            first_mult[i, j] = -1
        c = 0
        for k in range(m):
            v = nav[i, k]
            if v >= hi:                                  # at the high is not below it (audit of v0.3.0, D16)
                hi = v
                spell = 0
            else:
                spell += 1
                if spell > longest:
                    longest = spell
            if v < lo:
                lo = v
            if 1.0 - v / hi > worst:
                worst = 1.0 - v / hi
            if v < nav0:
                below += 1
            for j in range(mult.size):
                if first_mult[i, j] < 0 and v >= mult[j] * nav0:
                    first_mult[i, j] = k
            while c < check.size and check[c] == k + 1:
                at_check[i, c] = v
                c += 1
        nav_end[i] = nav[i, m - 1]
        nav_max[i] = hi
        nav_min[i] = lo
        nav_mdd[i] = worst
        under_longest[i] = longest
        below_start[i] = below


def _legs(fund):
    return [(1 if leg.kind == "call" else -1, float(leg.sign) * float(leg.units), float(leg.strike))
            for leg in fund.legs]


def fund_value(fund, market, S, t, v1, v2, table=None, model=None, return_outside=False, short=False):
    """Fund NAV per share at time t (years from today) for index levels S and factor variances v1, v2 (arrays):
    exp(-fee t) x (sum of legs at the model price) + cash. Prices come from `table` (a TwoFactorTable at the remaining
    maturity) or, without one, from the COS pricer with `model`'s factors (one state at a time). short=True: Black-76
    at the instantaneous vol sqrt(v1 + v2), the short-maturity limit, for the last days before expiry (see simulate).
    With return_outside=True also the number of leg prices the table could not give (priced by COS instead)."""
    tau = market.horizon - t
    S = np.atleast_1d(np.asarray(S, dtype=float))
    total = np.zeros(S.size)
    outside = 0
    if tau <= 1e-12:
        for kind, units, K in _legs(fund):
            total += units * (np.maximum(S - K, 0.0) if kind == 1 else np.maximum(K - S, 0.0))
    else:
        F = S * math.exp((market.rate - market.div_yield) * tau)
        DF = math.exp(-market.rate * tau)
        for kind, units, K in _legs(fund):
            if short:
                vol = np.sqrt(np.maximum(np.asarray(v1, dtype=float) + np.asarray(v2, dtype=float), sim.VOL_FLOOR ** 2))
                c = black.call_price_array(np.ones(F.size), K / F, np.ones(F.size), np.full(F.size, tau), vol)
            elif table is not None:
                c, off = pricetable.calls_two(table, np.log(K / F), v1, v2, return_outside=True)
                outside += off
            else:
                c = np.array([pricers.cos_prices(_at(model, a, b), 1.0, K / f, tau)[0]
                              for f, a, b in zip(F, np.atleast_1d(v1), np.atleast_1d(v2))])
            call = DF * F * c
            total += units * (call if kind == 1 else call - DF * (F - K))
    nav = math.exp(-fund.fee * t) * total + fund.cash
    return (nav, outside) if return_outside else nav


def _at(model, v1, v2):
    f1, f2 = model.f1, model.f2
    return DoubleHeston(f1.__class__(float(v1), f1.theta, f1.kappa, f1.eta, f1.rho),
                        f2.__class__(float(v2), f2.theta, f2.kappa, f2.eta, f2.rho))


def simulate(seed, npaths, fund, market, S0, times, model, stack, mu=None, checkpoints=(), chunk=20_000, path0=0,
             stream=0):
    """XX-style fund along npaths two-factor paths on `times` (year fractions from today; times[-1] must equal
    market.horizon). model: a heston.DoubleHeston whose v1, v2 are today's state; stack: a pricetable.TableStack for
    the same model, covering every remaining maturity on the grid. mu: the ETF's drift (None = rate - dividend yield).
    Returns per-path arrays as xxpaths.simulate (nav_end, nav_max, nav_min, nav_max_drawdown, longest_underwater,
    sessions_below_start, first_multiple, etf_end, nav_at_checkpoint), etf_at_checkpoint, iv_at_checkpoint (the
    model's implied vol at the first leg's strike; NaN outside the table's grid), nav0, outside (leg prices the table
    could not give, priced by COS instead) and short_sessions (sessions marked by the short-maturity rule)."""
    if not isinstance(model, DoubleHeston):
        raise ValueError("model must be a heston.DoubleHeston")
    t = np.asarray(times, dtype=np.float64)
    if abs(t[-1] - market.horizon) > 1e-12:
        raise ValueError("the time grid must end at the fund's target date (market.horizon)")
    if not (S0 > 0 and isinstance(chunk, int) and chunk >= 1):
        raise ValueError("S0 must be positive and chunk a whole number of paths")
    mu = market.rate - market.div_yield if mu is None else mu
    nsteps = t.size - 1
    check = np.asarray(sorted(checkpoints), dtype=np.int64)
    if check.size and (check[0] < 1 or check[-1] > nsteps):
        raise ValueError("checkpoints are step numbers from 1 to nsteps")
    nav0 = float(fund_value(fund, market, S0, 0.0, [model.f1.v0], [model.f2.v0], model=model)[0])
    out = {k: np.empty(npaths) for k in ("nav_end", "nav_max", "nav_min", "nav_max_drawdown", "etf_end")}
    out["longest_underwater"] = np.empty(npaths, dtype=np.int64)
    out["sessions_below_start"] = np.empty(npaths, dtype=np.int64)
    out["first_multiple"] = np.empty((npaths, len(MULTIPLES)), dtype=np.int64)
    out["nav_at_checkpoint"] = np.full((npaths, check.size), np.nan)
    out["iv_at_checkpoint"] = np.full((npaths, check.size), np.nan)
    out["etf_at_checkpoint"] = np.full((npaths, check.size), np.nan)
    outside, short_sessions = 0, 0
    K1 = _legs(fund)[0][2]
    every = tuple(range(1, nsteps + 1))
    for c0 in range(0, npaths, chunk):
        n = min(chunk, npaths - c0)
        o = stochvol.simulate_two_model(model, seed, n, t, mu=mu, checkpoints=every, path0=path0 + c0, stream=stream)
        S = S0 * np.exp(o["at_checkpoint"])                         # (n, nsteps)
        v = o["v_at_checkpoint"]                                    # (n, nsteps, 2)
        nav = np.empty((n, nsteps))
        for k in range(nsteps):
            tau = market.horizon - t[k + 1]
            short = 1e-12 < tau < stack.taus[0] - 1e-12                # below the stack's first table (see above)
            table = pricetable.table_at(stack, tau) if tau > 1e-12 and not short else None
            nav[:, k], off = fund_value(fund, market, S[:, k], float(t[k + 1]), v[:, k, 0], v[:, k, 1], table=table,
                                        return_outside=True, short=short)
            if c0 == 0:
                short_sessions += short
            outside += off
            j = np.flatnonzero(check == k + 1)
            if j.size:
                out["etf_at_checkpoint"][c0:c0 + n, j[0]] = S[:, k]
            if j.size and table is not None:
                F = S[:, k] * math.exp((market.rate - market.div_yield) * tau)
                out["iv_at_checkpoint"][c0:c0 + n, j[0]] = implied_vol_two(table, np.log(K1 / F), v[:, k, 0],
                                                                          v[:, k, 1])
        sl = slice(c0, c0 + n)
        _measures(nav, nav0, np.asarray(MULTIPLES), check, out["nav_end"][sl], out["nav_max"][sl], out["nav_min"][sl],
                  out["nav_max_drawdown"][sl], out["longest_underwater"][sl], out["sessions_below_start"][sl],
                  out["first_multiple"][sl], out["nav_at_checkpoint"][sl])
        out["etf_end"][sl] = S[:, -1]
    out["nav0"] = nav0
    out["outside"] = outside
    out["short_sessions"] = short_sessions
    return out


def implied_vol_two(table, k, v1, v2):
    """The model's implied vol at log-moneyness k and variances v1, v2 from a table (Black-76 of its call price)."""
    c = pricetable.calls_two(table, k, v1, v2)
    return black.implied_vols(c, 1.0, np.exp(k), table.tau)


def market_for(times, rate, div_yield):
    """A sim.Market whose horizon is the grid's last time."""
    return sim.Market(rate, div_yield, float(times[-1]))
