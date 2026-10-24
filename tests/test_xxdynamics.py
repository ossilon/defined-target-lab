"""definedtarget.xxdynamics and pricetable's table stacks: XX along two-factor paths, marked at the model's own price.

A coarse grid and a half-year horizon keep the test fast; the studies print the accuracy of their full grids.
Judges (tolerances fixed 2026-10-23, before the first run; SE = Monte Carlo standard error):
1. table_at: at a stored maturity it returns that table exactly; between maturities it is within 2e-5 per unit forward
   of a table built at that maturity, and from 0.1 years on within 2e-4 of COS on the coarse grid (first runs: one
   judge of 2e-4 against COS at every maturity; see the note at the check).
2. The starting NAV is the COS NAV; the end NAV is the payoff (fee and cash included) on every path.
3. The martingale identity: a bare call marked along the paths (no fee, no cash, zero rates) averages to today's
   price within 3 SE at three checkpoints.
4. The chunk size changes nothing, bit for bit.
5. _measures agrees with a plain Python reference on 50 random NAV paths (every measure).
6. iv_at_checkpoint is the Black-76 vol of the table's price at that state (1e-9).
7. Refusals: a one-factor model; a grid that does not end at the horizon.
8. The last days: below a stack's first table the sessions are counted and marked by Black-76 at sqrt(v1 + v2)
   (1e-12); the end is still the payoff.
"""
import math
from datetime import date

import numpy as np

from _harness import check, raises

from definedtarget import calendar as nyse, sim, xxdynamics as xd
from definedtarget.montecarlo import paths as lp
from definedtarget.volmodel import black, pricers, pricetable as pt
from definedtarget.volmodel.heston import DoubleHeston, Heston

SEED = 20261023
MODEL = DoubleHeston(Heston(0.02, 0.026, 5.1, 1.3, -0.78), Heston(0.018, 19480.0, 1e-6, 1.3, -0.78))
GRID = dict(k_min=-1.5, k_max=2.0, nk=141, s_max=(1.2, 1.2), ns=(31, 31))
times = lp.times_from_dates(nyse.sessions(date(2026, 10, 23), date(2027, 4, 23)))
H = float(times[-1])
# (first run, 2026-10-23: with n = 8 the error between stored maturities reached 4.1e-4 near two weeks to expiry,
#  above the 2e-4 judge; 16 tables, nearer the studies' 32, keep the judge)
stack = pt.build_stack(MODEL, H, n=16, **GRID)

# 1. table_at.
node = stack.taus[3]
check("table_at at a stored maturity returns that table exactly", np.array_equal(pt.table_at(stack, node).iv,
                                                                                stack.iv[3]))
# (second run, 2026-10-23: still 2.3e-4 at 5 days. Diagnosis: the interpolation adds 5.4e-6; the COARSE TEST GRID
#  itself errs by 2.3e-4 at 5 days (a k step of 0.025 against a smile scale of sigma sqrt(tau) = 0.015), and a fine k
#  step gives 2.1e-5. The judge mixed the two errors, so it is split: the interpolation against a table built at the
#  same maturity (2e-5, the full grid's own error at one month in test_vol_twofactor 9(b)), and the coarse grid
#  against COS from 0.1 years, where its step is fine enough.)
rng = np.random.default_rng(5)
interp, grid_err = [], []
for tau in (0.5 * (stack.taus[1] + stack.taus[2]), 0.37, 0.5 * (stack.taus[14] + stack.taus[15])):
    tab = pt.table_at(stack, tau)
    k, a, b = rng.uniform(-0.5, 0.8, 70), rng.uniform(0, 0.3, 70) ** 2, rng.uniform(0, 0.3, 70) ** 2
    got = pt.calls_two(tab, k, a, b)
    interp.append(float(np.max(np.abs(got - pt.calls_two(pt.build_two(MODEL, tau, **GRID), k, a, b)))))
    if tau >= 0.1:
        ex = np.array([pricers.cos_prices(xd._at(MODEL, x, y), 1.0, math.exp(kk), tau)[0]
                       for kk, x, y in zip(k, a, b)])
        grid_err.append(float(np.max(np.abs(got - ex))))
check(f"table_at between stored maturities is within 2e-5 per unit forward of a table built at that maturity "
      f"(worst {max(interp):.1e})", max(interp) < 2e-5, interp)
check(f"... and from 0.1 years on, within 2e-4 of COS on the coarse test grid (worst {max(grid_err):.1e})",
      max(grid_err) < 2e-4, grid_err)

# 2. Start and end.
mk = xd.market_for(times, 0.04, 0.012)
fund = sim.Fund((sim.Leg("call", 1, 1.2, 0.48),), cash=0.25, fee=0.0099)
NSTEPS = times.size - 1
o = xd.simulate(SEED, 4000, fund, mk, 1.0, times, MODEL, stack, checkpoints=(21, 63, NSTEPS))
n0 = xd.fund_value(fund, mk, 1.0, 0.0, [MODEL.f1.v0], [MODEL.f2.v0], model=MODEL)[0]
check("the starting NAV is the COS NAV", o["nav0"] == n0)
pay = math.exp(-fund.fee * H) * 0.48 * np.maximum(o["etf_end"] - 1.2, 0.0) + 0.25
check("the end NAV is the payoff on every path (fee and cash included)", np.allclose(o["nav_end"], pay, rtol=0,
                                                                                   atol=1e-14))
check("... and the ETF at the last checkpoint (the last session) is the ETF's end",
      np.array_equal(o["etf_at_checkpoint"][:, 2], o["etf_end"]))

# 3. The martingale identity (zero rates, so the forward is the index; a bare call).
bare = sim.Fund((sim.Leg("call", 1, 1.15, 1.0),))
m0 = xd.market_for(times, 0.0, 0.0)
ob = xd.simulate(SEED, 1 << 16, bare, m0, 1.0, times, MODEL, stack, checkpoints=(21, 63, 105))
c0 = ob["nav0"]
gaps = []
for j in range(3):
    x = ob["nav_at_checkpoint"][:, j]
    gaps.append((round(float(x.mean() / c0 - 1) * 100, 3), round(float(x.std(ddof=1) / math.sqrt(x.size) / c0) * 100, 3)))
check(f"the martingale identity: the marked bare call averages to today's price within 3 SE (gap %, SE %: {gaps})",
      all(abs(g) < 3 * s for g, s in gaps), gaps)

# 4. Chunks.
oa = xd.simulate(SEED, 3000, fund, mk, 1.0, times, MODEL, stack, checkpoints=(21, 63), chunk=1000)
ob2 = xd.simulate(SEED, 3000, fund, mk, 1.0, times, MODEL, stack, checkpoints=(21, 63), chunk=1500)
check("the chunk size changes nothing, bit for bit",
      all(np.array_equal(oa[k], ob2[k], equal_nan=True) for k in oa if isinstance(oa[k], np.ndarray)))


# 5. _measures against a plain reference.
def reference(nav, nav0):
    hi, lo, worst, spell, longest, below, first = nav0, nav0, 0.0, 0, 0, 0, [-1, -1, -1]
    for k, v in enumerate(nav):
        if v >= hi:
            hi, spell = v, 0
        else:
            spell += 1
            longest = max(longest, spell)
        lo = min(lo, v)
        worst = max(worst, 1 - v / hi)
        below += v < nav0
        for j, mlt in enumerate(xd.MULTIPLES):
            if first[j] < 0 and v >= mlt * nav0:
                first[j] = k
    return nav[-1], hi, lo, worst, longest, below, first


navs = np.exp(np.cumsum(rng.normal(0, 0.08, (50, 120)), axis=1))
outs = [np.empty(50) for _ in range(4)] + [np.empty(50, dtype=np.int64), np.empty(50, dtype=np.int64),
                                           np.empty((50, 3), dtype=np.int64), np.full((50, 1), np.nan)]
xd._measures(navs, 1.0, np.asarray(xd.MULTIPLES), np.array([60], dtype=np.int64), *outs)
ok = all(reference(navs[i], 1.0) == (outs[0][i], outs[1][i], outs[2][i], outs[3][i], outs[4][i], outs[5][i],
                                     list(outs[6][i])) and outs[7][i, 0] == navs[i, 59] for i in range(50))
check("_measures agrees with a plain Python reference on 50 random NAV paths (every measure)", ok)

# 6. iv_at_checkpoint.
tab63 = pt.table_at(stack, H - float(times[63]))
i = 7
sim_two =xd.stochvol.simulate_two_model(MODEL, SEED, 8, times, mu=0.04 - 0.012, checkpoints=(63,))
S63 = math.exp(float(sim_two["at_checkpoint"][i, 0]))
F63 = S63 * math.exp((0.04 - 0.012) * (H - float(times[63])))
k63 = math.log(1.2 / F63)
v63 = sim_two["v_at_checkpoint"][i, 0]
want = black.implied_vols(pt.calls_two(tab63, [k63], [v63[0]], [v63[1]]), 1.0, np.array([math.exp(k63)]),
                          tab63.tau)[0]
check("iv_at_checkpoint is the Black-76 vol of the table's price at that state (1e-9)",
      abs(o["iv_at_checkpoint"][i, 1] - want) < 1e-9, (o["iv_at_checkpoint"][i, 1], want))

# 8. The last days (added 2026-10-23 with the short-maturity rule, before its first run): with a stack from 7 days,
#    the sessions below it are counted and marked by Black-76 at sqrt(v1 + v2); the end is still the payoff.
st7 = pt.build_stack(MODEL, H, n=8, tau_min=7 / 365, **GRID)
o7 = xd.simulate(SEED, 500, fund, mk, 1.0, times, MODEL, st7, checkpoints=(NSTEPS - 1,))
n_short = int(sum(1 for k in range(1, times.size) if 1e-12 < H - times[k] < st7.taus[0] - 1e-12))
sim7 = xd.stochvol.simulate_two_model(MODEL, SEED, 500, times, mu=0.04 - 0.012, checkpoints=(NSTEPS - 1,))
S7, v7 = np.exp(sim7["at_checkpoint"][:, 0]), sim7["v_at_checkpoint"][:, 0, :]
tau7 = H - float(times[NSTEPS - 1])
F7 = S7 * math.exp((0.04 - 0.012) * tau7)
vol7 = np.sqrt(np.maximum(v7[:, 0] + v7[:, 1], sim.VOL_FLOOR ** 2))
want7 = math.exp(-fund.fee * float(times[NSTEPS - 1])) * 0.48 * math.exp(-0.04 * tau7) * F7 * \
    black.call_price_array(np.ones(500), 1.2 / F7, np.ones(500), np.full(500, tau7), vol7) + 0.25
check(f"below the stack's first table the sessions are counted ({o7['short_sessions']} of {NSTEPS}) and marked by "
      "Black-76 at sqrt(v1 + v2)", o7["short_sessions"] == n_short > 0
      and np.allclose(o7["nav_at_checkpoint"][:, 0], want7, rtol=1e-12, atol=0))
check("... and the end NAV is still the payoff", np.allclose(o7["nav_end"], math.exp(-fund.fee * H) * 0.48 *
                                                             np.maximum(o7["etf_end"] - 1.2, 0) + 0.25, rtol=0, atol=1e-14))

# 7. Refusals.
raises("a one-factor model is refused", lambda: xd.simulate(SEED, 10, fund, mk, 1.0, times, MODEL.f1, stack),
       "DoubleHeston")
raises("a grid that does not end at the horizon is refused",
       lambda: xd.simulate(SEED, 10, fund, mk, 1.0, times[:-1], MODEL, stack), "target date")
