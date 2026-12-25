#!/usr/bin/env python3
"""F18 with a fourth marking: synthetic XXs on REAL S&P 500 paths, marked by the v0.3.1 dynamics model from each
day's real VIX family (the depth pass's "F18 with marking D").

    py -I scripts\\marking_d_study.py [--data-as-of YYYY-MM-DD]      From target_funds/. Inputs: data/external/spx_daily_library.csv
                                                 (S&P 500 closes) and the captured Cboe VIX, VIX3M, VIX6M, VIX1Y.

Fixed before the first run (2026-10-23):
- The lives of F18 (scripts/slide_rule_test.py): a synthetic XX at every 21st session with 815 sessions of real
  history ahead; one call per $1 of start level at 1.27892 x the start, cash 0.2474 / (0.48 x 778.01), 0.99% fee
  paid by selling options, rate 4.86498% and dividend yield 1.03% held constant; ACT/365 from the real dates. Only
  lives whose every session has all four VIX-family closes (from 2009-09-18) are used, for all markings alike.
- Markings A (constant 0.77 x VIX1Y of the start day), B (the slide rule, 1 point per -10%) and C (0.77 x the day's
  VIX1Y) are F18's (its functions). D5 and D6: each session, the price of the FC2 model M5 or M6 (fc2.PARAMS) at that
  day's two factor variances (from that day's four indices by the model's term structure), by the COS pricer.
- Reported on the same lives: F18's table (largest drawdown, longest underwater, highest NAV / start: median and p90;
  share that touched 2x) for A, B, C, D5 and D6; the gaps |D - C| (median and p90); the model's vol at the strike
  against 0.77 x VIX1Y (median and 5-95% of the ratio over every life-session); and the measured slide of each
  marking's vol at the strike (points per -10% of the S&P: daily changes on daily log returns, and 63-session changes),
  pooled over all lives.
Prints aggregates only; research, not investment advice.
Added 2026-12-25 (audit of v0.3.1; nothing above changed): the S&P 500 file comes from the data folder that
DEFINEDTARGET_DATA names, --data-as-of reads the saved file versions of a date, and the run manifest names every data
file read, the four Cboe files included. The published output (FINDINGS F26): --data-as-of 2026-10-23.
"""
import argparse
import io
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import slide_rule_test as f18  # noqa: E402
from definedtarget import pricing  # noqa: E402
from definedtarget.forward import fc2, parse  # noqa: E402
from definedtarget.volmodel import pricers, termstructure as ts  # noqa: E402
from study_inputs import add_as_of, newest, recorded  # noqa: E402


def index_frame():
    """All four Cboe indices on their common dates (decimal vols)."""
    out = None
    for name in fc2.INDICES:
        rec = newest(f"{name}_History.csv")
        v = pd.read_csv(io.StringIO(parse.read_text(None, rec)))
        col = "CLOSE" if "CLOSE" in v.columns else v.columns[-1]
        d = pd.DataFrame({"date": pd.to_datetime(v["DATE"], format="%m/%d/%Y"), name: v[col].astype(float) / 100.0})
        out = d if out is None else out.merge(d, on="date")
    return out


def d_navs(S, t, v1, v2, params):
    """NAV per $1 of start level along one life, marked at the model's price for each session's state."""
    T = t[-1]
    out = np.empty(S.size)
    for i in range(S.size):
        tau = T - t[i]
        if tau <= 0:
            out[i] = max(S[i] - f18.K, 0.0)
            continue
        F = S[i] * math.exp((f18.R - f18.Q) * tau)
        DF = math.exp(-f18.R * tau)
        out[i] = DF * F * pricers.cos_prices(fc2.model_at(params, v1[i], v2[i]), 1.0, f18.K / F, tau)[0]
    return np.exp(-f18.FEE * t) * out + f18.CASH


def strike_vols(S, t, nav):
    """The Black-76 vol at the strike that the option part of each NAV carries (NaN at the end)."""
    T = t[-1]
    tau = T - t
    live = tau > 0
    F = S[live] * np.exp((f18.R - f18.Q) * tau[live])
    DF = np.exp(-f18.R * tau[live])
    opt = (nav[live] - f18.CASH) / np.exp(-f18.FEE * t[live])
    out = np.full(S.size, np.nan)
    out[live] = pricing.implied_vol_array(opt, F, np.full(F.size, f18.K), DF, tau[live])
    return out


def main():
    df, fetched, _ = f18.load()
    idx = index_frame()
    df = df.merge(idx, on="date").sort_values("date").reset_index(drop=True)
    S_all, V_all = df["close"].to_numpy(float), df["vix1y"].to_numpy(float) / 100.0
    states = {}
    for name in ("M5", "M6"):
        p = fc2.PARAMS[name]
        states[name] = ts.states_two(p["kappa1"], p["theta1"], p["kappa2"], p["c2"], fc2.TENORS,
                                     df[list(fc2.INDICES)].to_numpy(float), fc2.SD_INDEX)
    print(f"S&P 500 and the four indices on common sessions: {df['date'].iloc[0].date()} to {df['date'].iloc[-1].date()} "
          f"({len(df):,} sessions)")
    starts = range(0, len(df) - f18.LIFE, f18.EVERY)
    marks = ("A", "B", "C", "D5", "D6")
    res = {k: [] for k in marks}
    vols = {k: [] for k in marks}
    rets = []
    for s in starts:
        sl = slice(s, s + f18.LIFE + 1)
        S = S_all[sl] / S_all[s]
        t = (df["date"].iloc[sl] - df["date"].iloc[s]).dt.days.to_numpy(float) / 365.0
        v0 = f18.M_MULT * V_all[s]
        vv = {"A": np.full(S.size, v0), "B": np.maximum(v0 + f18.SLIDE * np.log(S) / math.log(0.9), f18.sim.VOL_FLOOR),
              "C": f18.M_MULT * V_all[sl]}
        navs = {k: f18.navs(S, t, v) for k, v in vv.items()}
        for name, key in (("M5", "D5"), ("M6", "D6")):
            st = states[name][sl]
            navs[key] = d_navs(S, t, st[:, 0], st[:, 1], fc2.PARAMS[name])
        for k in marks:
            res[k].append(f18.life_stats(navs[k]))
            vols[k].append(vv[k] if k in vv else strike_vols(S, t, navs[k]))
        rets.append(np.log(S))
    arr = {k: np.array(v, dtype=float) for k, v in res.items()}
    n = len(arr["A"])
    print(f"{n} synthetic XXs (every {f18.EVERY} sessions, {f18.LIFE}-session lives, about {len(df) / f18.LIFE:.1f} "
          f"separate spans)\n")
    print("| marking | largest drawdown: median / p90 | longest underwater (sessions): median / p90 | highest NAV / start: "
          "median / p90 | share that touched 2x |")
    print("|---|---|---|---|---|")
    names = {"A": "A constant vol", "B": "B slide rule (1 pt per -10%)", "C": "C real VIX1Y x 0.77",
             "D5": "D5 dynamics model M5", "D6": "D6 dynamics model M6"}
    for k in marks:
        a = arr[k]
        print(f"| {names[k]} | {np.median(a[:, 0]):.1%} / {np.quantile(a[:, 0], 0.9):.1%} | {np.median(a[:, 1]):.0f} / "
              f"{np.quantile(a[:, 1], 0.9):.0f} | {np.median(a[:, 2]):.2f} / {np.quantile(a[:, 2], 0.9):.2f} | "
              f"{a[:, 3].mean():.1%} |")
    print("\n| gap | largest drawdown, points: median / p90 | highest NAV / start: median / p90 |\n|---|---|---|")
    for x in ("D5", "D6", "B", "A"):
        d1 = np.abs(arr[x][:, 0] - arr["C"][:, 0]) * 100
        d2 = np.abs(arr[x][:, 2] - arr["C"][:, 2])
        print(f"| {x} vs C | {np.median(d1):.1f} / {np.quantile(d1, 0.9):.1f} | {np.median(d2):.2f} / "
              f"{np.quantile(d2, 0.9):.2f} |")
    print("\nThe model's vol at the strike against 0.77 x VIX1Y, over every life-session (median, 5-95%):")
    for k in ("D5", "D6"):
        ratio = np.concatenate([a / c for a, c in zip(vols[k], vols["C"])])
        ratio = ratio[np.isfinite(ratio)]
        print(f"  {k}: {np.median(ratio):.3f} ({np.quantile(ratio, 0.05):.3f} to {np.quantile(ratio, 0.95):.3f})")
    print("\nMeasured slide of each marking's vol at the strike, points per -10% of the S&P (pooled over lives): daily / "
          "63-session")
    to_pts = lambda b: 100 * b * math.log(0.9)  # noqa: E731
    for k in marks:
        dv, dr, dv63, dr63 = [], [], [], []
        for v, r in zip(vols[k], rets):
            ok = np.isfinite(v)
            v, r = v[ok], r[ok]
            dv.append(np.diff(v))
            dr.append(np.diff(r))
            dv63.append(v[63:] - v[:-63])
            dr63.append(r[63:] - r[:-63])
        b1 = np.polyfit(np.concatenate(dr), np.concatenate(dv), 1)[0]
        b63 = np.polyfit(np.concatenate(dr63), np.concatenate(dv63), 1)[0]
        print(f"  {names[k]}: {to_pts(b1):.2f} / {to_pts(b63):.2f}")
    return fetched


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    add_as_of(ap)
    args = ap.parse_args(sys.argv[1:])
    with recorded("marking_d_study", sys.argv[1:], args.data_as_of,
                  ("scripts/marking_d_study.py", "scripts/slide_rule_test.py")) as run:
        main()
    print(f"\nrun manifest: results/manifests/{run['path'].name}")
