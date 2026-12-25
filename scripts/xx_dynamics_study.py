#!/usr/bin/env python3
"""What a buyer of XX lives through under the v0.3.1 dynamics model, beside F17's constant vol and slide rule.

    py -I scripts\\xx_dynamics_study.py [--paths N] [--big N] [--skip-identities] [--data-as-of YYYY-MM-DD]
                                                                                        From target_funds/.

Fixed before the first run (2026-10-23):
Inputs: F17's 2026-10-13 example (SPY 778.01; XX = 0.48 calls at 995.01 + 0.2474 cash, 0.99% fee; rate 4.86498%;
dividend yield from the forward 882.2603; the real sessions to 2030-01-10), under the risk-neutral drift. The
two-factor state of 2026-10-13 comes from that close's VIX, VIX3M, VIX6M and VIX1Y (Cboe files) by each FC2 model's
term structure (definedtarget.forward.fc2.PARAMS: M5 validated, M6 refit). XX is marked every session at the model's
own price (definedtarget.xxdynamics; a stack of 32 two-factor tables from 7 days to the horizon, k from -2 to 4 in
steps of 0.0125, the fast vol to 150% in steps of 0.025 and the slow vol to 300% in steps of 0.05; states outside
priced by COS and counted; in the last days, below the first table, Black-76 at the instantaneous vol, counted).
Stacks are cached in the private data folder.
Rows: (1) constant vol 16.6% and (2) the slide rule (1 point per -10%), both F17's (xxpaths, seed 2026, 1 million
paths: they must reproduce F17's printed numbers); (3) M5 and (4) M6 (seed 2026, --paths paths, default 200,000).
Columns: F17's (P(end > start), P(end < 10% of start), median end / start, P(reach 2x / 5x / 10x), P(2x, then end
below 2x), mean largest drawdown, median longest underwater, median sessions below start, P(beats SPY)).
The martingale gap of the bare option (F17's form, sessions 100, 400, 700 and expiry), for all four markings.
The accuracy target's two identities for M5 and M6 (the private v0.3.1 brief): (a) the Monte Carlo price of XX's
option at expiry (--big paths, default 10^8, daily steps) within 3 SE of COS, with |bias| at most 0.1% of the price;
(b) the discounted model mark (tables built at each maturity, the slow vol in steps of 0.025) equal to today's price
within 3 SE at 12 checkpoints (every 67 sessions, 67 to 804), with SE at most 0.05% of the price (16 million paths).
The vol crush: the model's implied vol at XX's strike at sessions 63, 126 and 252, for paths 10%, 15% and 20% or more
below the start at session 63, as the change from day 0 (median, vol points), beside the slide rule's.
A trial run (4,000 paths, 2026-10-23) stopped at the stack's 1-day table: COS did not converge within 131,072 terms
(see xxdynamics). The stack now starts at 7 days, with the short-maturity rule below it, and the checkpoints of (b)
are every 67 sessions (every 68 would need 816 sessions). The trial printed only the two F17 rows, which match F17.
A second trial (4,000 paths for the rows, 4 million for identity (a); identity (b) at its full 16 million) ran every
part. Seen in it: the rows at 4,000 paths, (a) and (b) (both inside 3 SE; M5's SE at session 804 was 0.050%, just
above 0.05%), and the vol crush. Changed after it, for cost and clarity only: the grid now reaches k = 4 and a slow
vol of 300% (the old grid sent 0.7% (M5) and 1.8% (M6) of all marks to COS one by one, crash and high-vol states),
(b) uses its own grid with the finer slow-vol step, and a column P(end > 26.51) shows a buyer at the published NAV
(the markings start from different model NAVs: M5 23.96, M6 26.76, constant vol 26.49).
Prints aggregates only; research, not investment advice.
Added 2026-12-25 (audit of v0.3.1; nothing above changed): the run manifest names every data file read; --data-as-of
reads the saved file versions of a date; --skip-identities leaves out the accuracy target's two identities, most of
the run time (about 4 hours), and prints every other line of the full run.
"""
import argparse
import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import numpy as np  # noqa: E402

from definedtarget import calendar as nyse, sim  # noqa: E402
from definedtarget import xxdynamics as xd  # noqa: E402
from definedtarget import xxpaths as xp  # noqa: E402
from definedtarget.forward import fc2, fetch  # noqa: E402
from definedtarget.forward import forecast as fc  # noqa: E402
from definedtarget.montecarlo import manifest  # noqa: E402
from definedtarget.montecarlo import paths as lp  # noqa: E402
from definedtarget.volmodel import pricers, pricetable as pt, stochvol  # noqa: E402
from study_inputs import add_as_of, recorded  # noqa: E402

S0, R, SEED, DAY = 778.01, 0.0486498, 2026, date(2026, 10, 13)
GRID = dict(k_min=-2.0, k_max=4.0, nk=481, s_max=(1.5, 3.0), ns=(61, 61))          # the daily marks
GRID_B = dict(k_min=-2.0, k_max=4.0, nk=481, s_max=(1.5, 3.0), ns=(61, 121))       # identity (b): finer slow vol
PUBLISHED_NAV = 26.51                                                              # the 2026-10-13 published NAV
STACK_N, STACK_TAU_MIN = 32, 7.0 / 365.0
CHECK = (100, 400, 700)
CRUSH = (63, 126, 252)


def stack_for(model, horizon):
    """The model's table stack, from the private cache when it is there. The key holds the model, the grid and the
    SHA-256 of the code that builds tables (code review, 2026-10-24: without it, a change to the pricers would reuse
    stale tables)."""
    code = [manifest.sha256_code(REPO / "definedtarget" / "volmodel" / f)
            for f in ("pricetable.py", "pricers.py", "heston.py", "black.py")]
    key = json.dumps([[getattr(f, a) for a in ("theta", "kappa", "eta", "rho")] for f in (model.f1, model.f2)]
                     + [horizon, STACK_N, STACK_TAU_MIN, sorted(GRID.items()), code], default=list)
    path = fetch.data_dir() / "cache" / f"stack_{hashlib.sha256(key.encode()).hexdigest()[:16]}.npz"
    if path.exists():
        return pt.load_stack(path)
    st = pt.build_stack(model, horizon, n=STACK_N, tau_min=STACK_TAU_MIN, **GRID)
    path.parent.mkdir(parents=True, exist_ok=True)
    pt.save_stack(st, path)
    return st


def row(label, o, n0):
    r = o["nav_end"] / n0
    fm = o["first_multiple"]
    reach = [(fm[:, j] >= 0).mean() for j in range(3)]
    lost = ((fm[:, 0] >= 0) & (r < 2.0)).mean()
    beats = (r > o["etf_end"] / S0).mean()
    return (f"| {label} | {(r > 1).mean():.1%} | {(r < 0.1).mean():.1%} | {np.median(r):.2f} | {reach[0]:.1%} / "
            f"{reach[1]:.1%} / {reach[2]:.1%} | {lost:.1%} | {o['nav_max_drawdown'].mean():.1%} | "
            f"{np.median(o['longest_underwater']):.0f} | {np.median(o['sessions_below_start']):.0f} | {beats:.1%} | "
            f"{(o['nav_end'] > PUBLISHED_NAV).mean():.1%} |")


def identities(models, times, T, q, big):
    """The accuracy target's two identities for each model (see the module docstring)."""
    print("\nThe accuracy target's identities for the dynamics model (forward terms, the option per unit forward)")
    K = 995.01 / (S0 * math.exp((R - q) * T))
    for name, m in models.items():
        exact = float(pricers.prices(m, 1.0, K, T, check=True)[0])
        s1 = s2 = 0.0
        n = 0
        for c0 in range(0, big, 4_000_000):
            nn = min(4_000_000, big - c0)
            o = stochvol.simulate_two_model(m, SEED, nn, times, path0=c0)
            pay = np.maximum(np.exp(o["log_end"]) - K, 0.0)
            s1 += float(pay.sum())
            s2 += float((pay * pay).sum())
            n += nn
        mean = s1 / n
        se = math.sqrt(max(s2 / n - mean * mean, 0.0) / n)
        print(f"(a) {name}: Monte Carlo {mean:.6f} vs COS {exact:.6f}: bias {100 * (mean / exact - 1):+.4f}% "
              f"(SE {100 * se / exact:.4f}%; {n:,} paths, daily steps); within 3 SE: {abs(mean - exact) < 3 * se}; "
              f"|bias| at most 0.1%: {abs(mean / exact - 1) <= 0.001}")
        cps = tuple(range(67, 67 * 13, 67))                       # 12 checkpoints, sessions 67 to 804
        tabs = [pt.build_two(m, T - float(times[k]), **GRID_B) for k in cps]
        sums = np.zeros((len(cps), 2))
        n = 0
        for c0 in range(0, 16_000_000, 2_000_000):
            o = stochvol.simulate_two_model(m, SEED + 1, 2_000_000, times, checkpoints=cps, path0=c0)
            for j, tab in enumerate(tabs):
                x = o["at_checkpoint"][:, j]
                mark = np.exp(x) * pt.calls_two(tab, math.log(K) - x, o["v_at_checkpoint"][:, j, 0],
                                                o["v_at_checkpoint"][:, j, 1])
                sums[j] += float(mark.sum()), float((mark * mark).sum())
            n += 2_000_000
        cells, ok = [], True
        for j, k in enumerate(cps):
            mean = sums[j, 0] / n
            se = math.sqrt(max(sums[j, 1] / n - mean * mean, 0.0) / n)
            gap, rse = 100 * (mean / exact - 1), 100 * se / exact
            ok = ok and abs(mean - exact) < 3 * se and rse <= 0.05
            cells.append(f"{k}: {gap:+.3f}% (SE {rse:.3f}%)")
        print(f"(b) {name}: discounted mark / today's price - 1 at sessions " + "; ".join(cells)
              + f"; all within 3 SE with SE at most 0.05%: {ok}")


def arguments(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=200_000)
    ap.add_argument("--big", type=int, default=100_000_000)
    ap.add_argument("--skip-identities", action="store_true")
    add_as_of(ap)
    return ap.parse_args(argv)


def main(argv):
    a = arguments(argv)
    times = lp.times_from_dates(nyse.sessions(DAY, date(2030, 1, 10)))
    T = float(times[-1])
    q = R - math.log(882.2603 / S0) / T
    mk = sim.Market(R, q, T)
    xx = sim.Fund((sim.Leg("call", 1, 995.01, 0.48),), cash=0.2474, fee=0.0099)
    bare = sim.Fund((sim.Leg("call", 1, 995.01, 0.48),))
    idx = {n: fc.index_close(n, DAY, None, False)[0] / 100.0 for n in fc2.INDICES}
    models = {}
    for name in ("M5", "M6"):
        p = fc2.PARAMS[name]
        v1, v2 = fc2.states(p, [idx[n] for n in fc2.INDICES])
        models[name] = fc2.model_at(p, v1, v2)
    print(f"XX, {times.size - 1} sessions to 2030-01-10, risk-neutral drift; the VIX family on {DAY}: "
          + ", ".join(f"{n} {100 * idx[n]:.2f}" for n in fc2.INDICES))
    for name, m in models.items():
        F = S0 * math.exp((R - q) * T)
        iv0 = float(pricers.implied_vols(m, F, np.array([995.01]), T)[0])
        print(f"  {name}: state v1 {m.f1.v0:.5f}, v2 {m.f2.v0:.5f}; the model's vol at XX's strike {100 * iv0:.2f}%")
    print("\n| marking | P(end > start) | P(end < 10% of start) | median end / start | P(reach 2x / 5x / 10x) | "
          "P(2x, then end below 2x) | mean max drawdown | median longest underwater | median sessions below start | "
          "P(beats SPY) | P(end > 26.51, the published NAV) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    outs = {}
    for label, slide in (("constant vol 16.6% (F17; 1M paths)", 0.0), ("slide rule 1 pt (F17; 1M paths)", 0.01)):
        o = xp.simulate(SEED, 1_000_000, xx, mk, S0, times, 0.166, 0.166, slide=slide, mu=R - q)
        print(row(label, o, o["nav0"]))
    stacks = {name: stack_for(m, T) for name, m in models.items()}
    for name, m in models.items():
        o = xd.simulate(SEED, a.paths, xx, mk, S0, times, m, stacks[name], checkpoints=CRUSH)
        outs[name] = o
        print(row(f"dynamics {name} ({a.paths:,} paths)", o, o["nav0"]))
    for name, o in outs.items():
        print(f"  {name}: starting NAV {o['nav0']:.4f} (the 2026-10-13 published NAV was 26.51); states outside the "
              f"grid priced by COS: {o['outside']:,}; sessions marked by the short-maturity rule: {o['short_sessions']}")

    ck = CHECK + (times.size - 1,)
    disc = np.exp(-R * times[list(ck)])
    print(f"\nmartingale gap, bare option, risk-neutral: mean of discounted mark / today's price - 1 (+/- 1 SE) at "
          f"sessions {', '.join(str(k) for k in ck)}")
    for label, slide in (("constant vol", 0.0), ("slide rule 1 pt", 0.01)):
        o = xp.simulate(SEED, 1_000_000, bare, mk, S0, times, 0.166, 0.166, slide=slide, checkpoints=ck)
        d = disc * o["nav_at_checkpoint"] / o["nav0"]
        print(f"| {label} | " + " | ".join(f"{100 * (c.mean() - 1):+.2f}% (+/- {100 * c.std(ddof=1) / math.sqrt(c.size):.2f}%)"
                                           for c in d.T) + " |")
    for name, m in models.items():
        o = xd.simulate(SEED, a.paths, bare, mk, S0, times, m, stacks[name], checkpoints=ck)
        d = disc * o["nav_at_checkpoint"] / o["nav0"]
        print(f"| dynamics {name} | " + " | ".join(
            f"{100 * (c.mean() - 1):+.2f}% (+/- {100 * c.std(ddof=1) / math.sqrt(c.size):.2f}%)" for c in d.T) + " |")

    if a.skip_identities:
        print("\n--skip-identities: the accuracy target's identities (a) and (b) were not run.")
    else:
        identities(models, times, T, q, a.big)

    print("\nThe vol crush: the model's vol at XX's strike, change from day 0 (median, vol points), for paths down by "
          "at least 10/15/20% at session 63")
    print("| marking | down >= 10%: sessions 63 / 126 / 252 | down >= 15% | down >= 20% |\n|---|---|---|---|")
    for name, o in outs.items():
        m = models[name]
        F0 = S0 * math.exp((R - q) * T)
        iv0 = float(pricers.implied_vols(m, F0, np.array([995.01]), T)[0])
        cells = []
        for fall in (0.10, 0.15, 0.20):
            down = o["etf_at_checkpoint"][:, 0] <= S0 * (1 - fall)          # CRUSH[0] = session 63
            d = (o["iv_at_checkpoint"][down] - iv0) * 100
            cells.append(" / ".join(f"{np.nanmedian(d[:, j]):+.2f}" for j in range(3)) + f" ({int(down.sum()):,} paths)")
        print(f"| dynamics {name} | " + " | ".join(cells) + " |")
    print("| slide rule 1 pt | " + " | ".join(f"{100 * 0.01 * math.log(1 - f) / math.log(0.9):+.2f} at the fall, "
                                             "no decay" for f in (0.10, 0.15, 0.20)) + " |")
    return 0


if __name__ == "__main__":
    args = arguments(sys.argv[1:])
    with recorded("xx_dynamics_study", sys.argv[1:], args.data_as_of, ("scripts/xx_dynamics_study.py",),
                  seeds=[SEED]) as run:
        rc = main(sys.argv[1:])
    print(f"\nrun manifest: results/manifests/{run['path'].name}")
    sys.exit(rc)
