# Findings and build log

A result counts only after this file records it, with the code that produced it, its data and its date.

## Build log

**S0, 2026-10-14.**
- First capture: 4 latest-day Roundhill files, 10 holdings days (2026-09-30 to 10-13), 4 fund
  documents, Cboe VIX/VIX3M/VIX6M/VIX1Y and Treasury par curves for 2024-2026. A second run returned "unchanged"
  for every file (idempotent).
- FRED refused scripted CSV downloads (timeouts and connection resets); the code switched to Treasury's own file.
- Tests at the end of S0: 60 checks, 0 failures.
- With the user's OK, a daily routine (`scripts/daily.py`) and a local scheduled task (Tuesday to Saturday, after
  Roundhill's updates) went live; the first run succeeded.

**S1, 2026-10-14 (with audit A1).**
- Built: curves (Treasury par-to-zero bootstrap), dividends (SPY ex/pay dates, projection, escrowed and continuous
  forwards), pricing (numba Black-76, Greeks, implied-vol solver), valuation, ratio, spec + funds/xx.json, marks.
- Speed (after compilation; single-threaded, one core of an Intel Core i7-13700K with 16 cores / 24 threads;
  median of 7 runs on 2026-10-14; numba 0.68, numpy 2.5.3, Python 3.13.15): 1M option prices in 0.033 s
  (range 0.033-0.035); 1M implied vols in 0.34 s (range 0.338-0.342).
- **Audit A1** was an independent audit. Verdict: **usable with caveats**. Independent code (its own calendar,
  bootstrap and Black-76) reproduced the 2026-10-13 implied vol (16.60845% vs 16.60847%), every Greek, and all 10
  days' implied vols to 2e-7. The corrections appear below (F1, F4, F6, F7, F8, F9) and in the code: the box rate now uses the
  effective date; a dividend-growth sensitivity runs every day; a stale curve (> 5 days), stale dividends
  (> 100 days), a missing spot or a NaN implied vol now stop the run; tests pin the headline values; real-data
  tests moved to the git-ignored `tests/realdata_local.py`; `scripts/scan_identifiers.py` removes personal
  identifiers. A second independent audit of the pricing core runs before v0.2 builds on it.
- Tests after the fixes: 148 checks, 0 failures (130 public checks on synthetic numbers + 18 real-data checks that
  run locally from the git-ignored `tests/realdata_local.py`).

**S2, 2026-10-14 (no audit at this step).**
- Renamed the package `targetfund` → `definedtarget` (user decision); tests unchanged.
- Built: `analytics` (break-evens, required growth, lognormal odds and outcome percentiles; checked against a
  2M-path simulation), `report` (daily one-page report, Markdown + HTML, with daily attribution), `calc` + CLI
  (`py -m definedtarget calc | daily | report | prospectus`), `ledger` (hash-chained predictions),
  `forward/routine` (the daily routine, which now also prices and reports; stale or missing inputs trigger STOPs),
  `docs/learn/01-04`, README.
- Drafted hypotheses H2-H8 and parked H1, H9 in `forward/hypotheses_draft.json`; they await the user's approval
  before freezing.
- Tests: 184 checks, 0 failures. Identifier scan: 0 problems in 56 publishable files.

**S3, 2026-10-14/15 (with audit A2).**
- Froze protocol P1 and 20 hypotheses on 2026-10-14 (the ledger records the exact UTC time); OpenTimestamps
  stamped the frozen bytes.
- Release prep: MIT license, `pyproject.toml`, CHANGELOG, CITATION.cff, a license guard in the test suite, an
  active-voice pass over code comments, version 0.1.0. Added F10 and F11 (exploratory).
- **Audit A2** was an independent audit. Verdict: safe for a private repository, not yet public. It re-derived the
  2026-10-13 implied vol (0.1660847), every exploratory number in the ledger and the F10 ladder with its own code. Fixed after it: the ledger keeps its line endings
  and `.gitattributes` protects them (the timestamp proof would otherwise fail after upload); a test pins the
  frozen bytes; the daily tracker prices the days it can and lists the rest (a fresh copy stopped on day one);
  the scanner matches .gitignore the way git does and allows the author's handle only in the attribution lines;
  F10/F11 and README wording no longer claim more than one snapshot shows; the F10 method moved into tested code
  (`analytics.call_spread_prob`, `prob_above_from_spreads`); two calculator crashes; a repeated download failure
  now stops the run; stale "H1 parked" text; PEP 639 license metadata. Protocol P2 records the clarifications a
  verdict script needs, without changing any band.
- Tests: 251 checks, 0 failures (233 public + 18 local real-data). Identifier scan: 0 problems in 65 publishable
  files.

## Results

### S0: what the issuer's own files show (2026-10-14; `scripts/build_tables.py`, data to the 2026-10-13 close)

**F1. Each XX share holds calls on exactly 0.48 SPY shares.** Contracts per share equal 0.0048 on every close
from 10/01 to 10/13, through a 1-share redemption (10/01) and creations of +30,000 shares (10/06) and +20,000
shares (10/12) (seed day: 48/10,001). Creations buy options in proportion, so fund flows do not change a buyer's
exposure per share.

**F2. NetAssets ÷ shares gives the published NAV, and the holdings lines account for it to within half a cent per
share.** NetAssets/shares rounds to the published NAV on all 10 days. The itemized lines (option + money market +
Cash & Other) differ from NetAssets by −$81 to +$185 after the seed day. The gap changes sign, so the accrued fee
alone cannot explain it; its cause stays OPEN. Seed day: NetAssets equals exactly 10,001 × $24.20, while the lines
give $24.206 per share; cause unexplained.

**F3. The cash buffer holds about 1% (0.90-1.02% of net assets).** It sits in a money-market fund plus a
"Cash & Other" line. On a creation day the two lines can swing large and opposite while the trade settles (10/07:
+$834,837 and −$824,764), so the code always adds them together.

**F4. Two-decimal option marks: evidence, but confounded.** The marks carry 2 decimals on 9/30 (seed), 10/06 and
10/12 (the two creation days) and 4 decimals otherwise. But audit A1 found that Roundhill rewrote exactly the
10/05, 10/06 and 10/12 files the next day, and each rewrite strips trailing zeros from every field (10/05's
"54.924" reads 54.9240). So the data cannot separate "a 2-decimal mark is the fund's own trade price" from "the
revision replaced the mark". The frozen hypothesis H1 tests creation days with this confound in view; the capture
now keeps every version of a revised file.

**F5. The issuer revises holdings files the next day.** The files for the 10/05, 10/06 and 10/12 closes carry
server timestamps of 15:42-20:03 UTC the following day, after first publication around 23:00 UTC. The capture
re-checks recent days and keeps every version.

Could not test: the content of those revisions (the capture never saw the first versions); the seed price (no
document states it).

### S1: what the daily marks imply (2026-10-14; `scripts/implied_vols.py`, `scripts/ratio_band.py`)

Data: Roundhill holdings marks 2026-09-30..10-13. Spot: Roundhill's reference close for 10/13; TradingView
AMEX:SPY closes for earlier days (they match Roundhill on 10/13 and track SPYM in Roundhill's holdings). US Treasury
par curves (same day; Columbus Day 10/12 uses 10/09). SPY dividends to 2026-09-18 from a Yahoo chart file
(secondary source; State Street check pending), projected at 5%/yr growth (ASSUMED). Model: Black-76 on the
escrowed-dividend forward, ACT/365. Audited (A1).

**F6. The marks imply a volatility of about 16.5-16.9% and a leverage of about 5.6.** Base case (Treasury curve,
no spread, discrete dividends):

| Quantity (per XX share unless stated) | Range over the 10 closes |
|---|---|
| Implied vol | 16.51% - 16.93% |
| ... financing spread +25 / +50 bp | -0.39 / -0.79 points (the largest input uncertainty) |
| ... dividend growth 0% / 10% (base 5%) | -0.15 / +0.16 points |
| ... continuous dividend yield instead of discrete | -0.01 to -0.03 points |
| Delta per option | 0.379 - 0.408 SPY shares (each XX share ≈ 0.18-0.20 SPY shares) |
| Elasticity ("leverage") | 5.50 - 5.77 (% NAV move per 1% SPY move) |
| Vega | 9.2 - 10.1% of NAV per volatility point |
| Rho | 14.5 - 15.4% of NAV per percentage point of rates |
| Theta (spot, vol and curve held) | -0.13% of NAV per calendar day: about half time decay, half carry; -0.05% if SPY drifts along its forward (see F8) |
| Risk-neutral P(SPY above 995.01 at expiry) | 0.27 - 0.29 in the simple lognormal model (a market price, not a forecast); listed call spreads give about 0.39 (F10) |
| Cash break-even for the option bought at the mark | SPY 1,044.7 - 1,052.3 at expiry |

The two creation days (10/06, 10/12) show the highest implied vols (16.93%, 16.85%); the 10/01 redemption day
does not (16.51%). Ordinary days move 0.1-0.25 points, so these numbers fit H1 without supporting it.

**F7. The S&P "finish line" sits near 10,000 (central ~9,995), and its range depends on the history used.** The
7-session median S&P/SPY ratio nearest Jan 10 rose from 10.0008 (2011) to 10.0369 (2026), with small dips in 2016
and 2026. Effective trigger at 2030-01-10 (995.01 × ratio):

| Sample start | Range of 4-year changes applied to the 2026 ratio | Fitted line at 2030 |
|---|---|---|
| 1994 | 9,955 - 10,040 | 9,993 |
| 2005 / 2008 | 9,968 - 10,002 | 9,994 / 9,998 |
| 2011 / 2015 | 9,989 - 10,001 | 10,002 / 10,001 |

Overlapping spans produce these ranges, so they describe history; they do not form confidence intervals. An
independent October-anchored check in audit A1 gave 9,997.5. Pricing runs on SPY, so these figures leave it
unchanged; a 20-point S&P difference equals about 1.5% of option value. The planning estimate "~9,980-9,995" ran
too low. Data caveat: the local library stores SPY closes from a BATS export, not the official close; medians damp
the noise.

**F8. "Time decay" has two parts, and its size depends on the dividend convention.** With discrete dividends,
holding SPY's price flat for a day costs about 0.0721 per option on 2026-10-13 (-0.13% of NAV). About half is time
decay (0.0368: the option's time value shrinks with the forward price held fixed) and half is carry (0.0353: with
SPY flat, the forward price falls by a day of interest net of dividends). If SPY instead drifts along its forward,
as the option price assumes on average, a day costs about -0.053% of NAV. With a continuous dividend yield the
flat-SPY cost is about 0.0627; SPY's daily dividend accrual explains the 0.0094 gap. The conventions differ in
timing, not in total. In the discrete model SPY's price drops by the dividend on the ex-date, and the option, which
never receives it, keeps its value. The continuous model spreads the dividend across the quarter. Over a quarter
both lose about the same (flat spot for 91 days: -5.78 vs -5.70 per option, audit A1). Hypothesis H5 tests which
convention the vendor uses (first test: SPY ex-date 2026-12-18).

*v0.1.1 correction (audit B10a).* v0.1.0 stepped one day across an ex-date without taking the dividend off SPY's
price, so on the eve of an ex-date its theta showed a false gain. Projected with the 2026-10-15 inputs, the report
for 2026-12-17 would have shown +1.24% of NAV per day; the corrected value is -0.14% (the day before: -0.13%).
v0.1.1 also adds a dividend line to the daily attribution on ex-dates, so SPY's price drop does not read as a loss
the option did not suffer.

**F9. The pricing vendor discounts at about 0.5 points above Treasuries, at least short-dated.** XBOX's SPY box
spread (expiry 2026-12-30), valued as of each file's effective date, implies a steady 4.62-4.65% (continuous),
against a same-term Treasury zero rate of 4.12-4.17%: a gap of +47 to +50 bp. This one short-dated instrument does
NOT show the rate at 3 years. If a similar gap applied to XX's option, the implied vol would run about 0.75-0.8
points below the base case (the +50 bp column). Corrected after audit A1: the first version used the close date
(false Friday dips) and compared a continuous rate with bond-equivalent yields. Since v0.1.1 the model table flags
weaker box evidence: `box_leg_decimals` (2 decimals on the legs suggests traded prices, not the vendor's 4-decimal
model) and `box_flow_day` (XBOX's shares changed). On 2026-10-15 both flags fire and the rate reads 4.48%, so that
day says little about the vendor's rate (audit B10a).

**F10. The listed S&P 500 options price more modest wins than the simple model; at 5× and 10× the two cannot be
told apart.** Exploratory, one snapshot: delayed Cboe bid/ask quotes for the S&P 500 Dec-2029 calls (strikes
8,000-15,000), read through TradingView early on 2026-10-14 (New York time) and kept local. The read fell after the
2026-10-13 close but inside Cboe's overnight session, so the quotes may not be the regular-session closing quotes.
Method (`definedtarget.analytics.call_spread_prob` and `prob_above_from_spreads`, tested on synthetic quotes): a
call spread (one call minus a higher-strike call) divided by the strike gap and the discount factor gives the
market's average risk-neutral chance of finishing above a level between the two strikes; the code interpolates the
log of that chance between spread centers and extends the last trend beyond the last center (14,500). The simple
model is the report's lognormal at XX's own implied vol (16.61%), to the listed expiry. A buyer at NAV ($26.51):

| XX ends at | S&P needed | Price growth per year | Simple model | Listed options |
|---|---|---|---|---|
| Options pay anything | 9,995 | 7.9% | 28.5% | 39% |
| Break even (1×) | 10,563 | 9.8% | 22.6% | 29% |
| 2× | 11,136 | 11.6% | 17.6% | 21% |
| 3× | 11,708 | 13.3% | 13.6% | 15% |
| 5× | 12,854 | 16.6% | 7.9% | 7% (3-11% across the bid/ask quotes) |
| 10× | 15,719 | 24.1% | 1.8% | about 1% (0-3%; extrapolated beyond the last spread) |

The volatility skew drives the gap in the first rows: lower strikes trade at higher implied vol (near 10,000 the
listed skew runs -0.165 vol per unit of log-strike), and the skew contributes about 10 of the 10.5 points at the
strike. Only the first rows are robust: the 9,000-11,000 spread bounds the first row at 36-42% even at the worst
bid/ask prices, while the 5× and 10× rows overlap the simple model within their quote ranges. Other limits: one day;
the S&P forward comes from SPY's forward times the S&P/SPY ratio (this affects the implied vols and the simple
model, not the call-spread odds); the listed calls settle on 2029-12-21, three weeks before XX's option (the report's
own figure to 2030-01-10 is 29.1%, not 28.5%). Risk-neutral odds are prices, not forecasts. In implied-vol terms
XX's mark (16.61%) sits at the listed 10,000 call's bid (16.65%), below its mid (17.26%). Hypotheses H13, H17 and H19
test these points daily from 2026-11-01. Audit A2 re-derived every number in this table with its own code.

**F11. Over one two-week span, XX's extra day-to-day leverage did not build up.** Exploratory, 10 closes; weak
evidence. Day to day, NAV moved 1.15-1.25 times the model elasticity of about 5.6 (1.26 against the same day's
elasticity, 1.25 against the previous close's). A volatility slide fits it: the vendor's implied vol rose about
0.13-0.18 points per 1% SPY move (a one-variable slope; R² 0.20 on 9 changes, 0.62 on the 3 clean ones), which adds
1.23-1.31 times. But from 2026-09-30 to 2026-10-13, SPY rose 2.02% while implied vol rose only 0.09 points; a slide
that lasted would have added 0.37. One span cannot separate a fading slide from noise: the gap of 0.28 points is
smaller than the noise one would expect over nine days of independent changes (about 0.5 points). Hypotheses H8
(day to day) and H14 (10-session spans) test both from 2026-10-14.

**F12. When the S&P falls, the 3-year volatility at XX's strike hardly moves on average. At the time of each trade, it
rises by 0.3 points per 10% fall between trades (SE 0.24), and by about 0 at weekly spacing.** Measured on 2026-10-17
for the browser simulator's "vol follows the S&P" default. Corrected on 2026-12-25, after an independent audit.

What an earlier version said, and why it changed:
- It said that this volatility "rises only about 1 point per 10% fall: a fifth of what one-year volatility does". It
  also said that "+1.1 is more likely too low than too high". Both statements were wrong.
- Each implied vol pairs the price of an earlier trade with the closing index. If the index falls after the trade, the
  computed vol is too high. If the index rises, the vol is too low. So this timing error pushes the slide up, not
  toward zero.
- The last trade comes at a median of 2.8 hours before the close. Then 37% of the day's move is still to come.
- No verdict changes. The frozen texts that quote the first version stay as they are.

The slide is the change in implied volatility (points) for a 10% fall. It comes from a regression on the S&P's log
return. This is the table of the earlier version. It uses the closing index:

| Series | Span | Window | Slide per -10% (standard error) | R² |
|---|---|---|---|---|
| VIX1Y (Cboe one-year index) | 2007-2026 | 1 / 5 / 21 / 63 days | +4.6 / +4.3 / +4.8 / +4.3 (0.05-0.40) | 0.55-0.60 |
| Listed S&P 500 Dec-2029 10,000 call, implied vol of each day's last trade | 2024-06 to 2026-09, 252 traded days | consecutive trades | +1.1 (0.13) | 0.22 |
| ... days with 5 or more contracts | same | consecutive trades | +1.1 (0.15) | 0.30 |
| ... last trade of each week | same | weekly | +0.8 (0.17) | 0.17 |
| ... last trade of each month | same | monthly | -0.3 (0.33) | 0.02 |
| VIX1Y on the same traded days | same | consecutive trades | +5.0 (0.21) | 0.69 |

Those standard errors treat the pairs as independent. With an error that allows for serial correlation, the SE of the
first listed row is about 0.4, not 0.13. The code of today gives +1.2 for that row. The rate conventions of the first
run probably differed.

The corrected table uses the index at the time of each trade (248 days, 2024-08-16 to 2026-09-30). Its errors allow for
serial correlation. Both columns use the same pairs:

| Pairs of trades of the listed call | With the closing index | With the index at the time of the trade (SE) |
|---|---|---|
| Consecutive trades | +1.15 | +0.3 (0.24) |
| Consecutive trades, days with 5 or more contracts | +1.05 | +0.15 (0.21) |
| Weekly | +0.8 | -0.05 (0.17) |
| Monthly | -0.3 | -0.2 (0.3) |
| About 63 sessions apart | +0.3 | +0.3 (0.14) |

These errors are too small for some rows. `scripts/serial_errors.py` makes data with a known truth and counts how often
an interval of 1.96 errors holds it. For 97 independent pairs (about the weekly row) it does so 92% of the time. For
216 pairs that overlap, as in the last row, it does so 60% of the time. The error of that row is about half of the true
one.

One episode is different. The pairs from March to May 2025 give +1.0 (SE 0.13, 28 pairs). All other pairs give -0.2
(SE 0.17).

At the trade times, the vol was 14.4% on 2025-03-07 and 15.7% on 04-07, when the S&P was 12.7% lower. It was
15.3% on 04-08 and 14.8% on 04-09. The earlier version gave 14.0%, 16.3% and 13.5% for 03-07, 04-08 and 04-09. The start
date matters too. From the high of 2025-02-19 to 04-07 the S&P fell 18.9%, and the vol rose only 0.9 points.

The listed call has the same strike as XX's option (S&P 10,000 ≈ SPY 995.01) and an expiry three weeks earlier. So its
implied vol is the closest public proxy for XX's. In late September 2026 it traded at 17.0-17.3%, against the vendor's
16.4-16.9% marks for XX.

What it means:
- XX's "volatility cushion" in a crash is small, and the slide that you assume decides a crash scenario. On the
  2026-10-13 example (simulator model), an instant 10% fall takes NAV down 45.8% with no vol change. It takes NAV down
  about 44% at a slide of +0.3, and 38.4% at +1.0. If XX's vol moved like VIX1Y (+4.6), the fall is only 10.0%.
- The simulator uses +1.0 point per -10% as its default slide. This is an assumption for a crash, not a measured
  average. In the trades of the listed call, only spring 2025 supports it. The switch and the slider let you try
  others.
- A fixed strike moves further out of the money as the S&P falls. The skew (F10) then lowers its vol by about 1.7 points
  per 10%. This helps to explain why the slide is so much smaller than that of VIX1Y.

Limits:
- Trading is thin, often one contract a day.
- The times of the trades come from intraday bars that the project got after the first version. The repository
  holds the estimator of the errors, but not the script of this check, because the bars stay private.
- Rates and the dividend yield are assumptions (Treasury zero curve; SPY's trailing 12-month yield).
- F11 saw the vendor's marks move the other way over ten closes. The simulator applies the slide to rises and falls
  alike, so the rally side is an extrapolation.

Data stay local (TradingView quotes and Cboe's VIX1Y file). This file gives only statistics. Code:
`scripts/measure_vol_slide.py` (the VIX1Y rows, from your own closes and Cboe's free file).

**F13. Over stretches as long as XX's life, the S&P has cleared XX's break-even about a third to a half of the
time.** Measured 2026-10-17 for the simulator's odds rows (`scripts/history_windows.py`, Shiller's monthly data).
Every 39-month window (3¼ years, one starting each month), annualized:

| Start | Windows (separate) | Total return: median / top 25% / top 10% / top 5% / best | Price only: median / top 10% |
|---|---|---|---|
| 1871 | 1,831 (~46) | 10.0% / 16.1% / 22.5% / 26.6% / 40.2% | 5.6% / 17.5% |
| 1950 | 883 (~22) | 11.7% / 16.5% / 21.5% / 26.0% / 33.5% | 8.8% / 17.9% |
| 1988 | 427 (~10) | 12.4% / 16.4% / 21.4% / 27.0% / 33.5% | 10.2% / 19.4% |

The best window began in mid-1926 and ended just before the 1929 crash. A check on the daily S&P 500 total-return
index (1988-2026) gives 12.5% / 16.6% / 22.1% / 27.0% / 34.4%, close to Shiller's monthly figures.

Share of windows whose price growth cleared XX's bars (2026-10-13 example): reaching the strike (7.9%/yr) 41% since
1871, 56% since 1950, 69% since 1988; breaking even at NAV (9.8%/yr) 33%, 43%, 52%; the 16% row's median path
(13.3%/yr) 20%, 23%, 27%. The option price implies a 23% chance of profit, below the historical shares since 1950:
stocks have paid a reward for their risk, and option prices do not include it.

Caveats: the windows overlap (about 46 separate ones since 1871, 22 since 1950, 10 since 1988), so these shares are
rough. They ignore today's starting valuation; high valuations have been followed by lower returns, and the planned
history study conditions on it (CAPE). Shiller's price is a monthly average, which smooths the windows a little.
The simulator's odds rows run to a 24% mean total return (its median path is about history's top 10%), plus a custom
row that flags inputs beyond history's top 5% and its best.

**F14. A gaming GPU prices XX's option by Monte Carlo about 25 times faster than all 24 CPU threads, but only on
big batches.** Measured 2026-10-17 (`scripts/b17a_gpu_first_test.py`; i7-13700K, numba 0.68 on 24 threads; NVIDIA
RTX 3080 10 GB, CuPy 14.2 with CUDA 13.2). One lognormal end price per path; the README's 2026-10-13 example (exact
Black-76 value 54.677436). Median of 3 runs up to 100 million paths, one run at 1 billion:

| Engine | 10 thousand | 1 million | 100 million | 1 billion | Speed at the largest size |
|---|---|---|---|---|---|
| numpy, 1 core | 0.000 s | 0.025 s | 2.83 s | (not run) | 35 million paths/s |
| numba, 24 threads | 0.000 s | 0.003 s | 0.203 s | 2.006 s | 498 million paths/s |
| CuPy, 64-bit | 0.001 s | 0.002 s | 0.037 s | 0.340 s | 2.9 billion paths/s |
| CuPy, 32-bit | 0.001 s | 0.001 s | 0.010 s | 0.080 s | 12.5 billion paths/s |

All 19 estimates sat within 3 standard errors of the exact value (largest gap 1.73 SE). At 1 billion paths the
standard error is 0.004 on a price of 54.68 (0.007%).

What it teaches, for the v0.3 engine:
- Small jobs belong on the CPU. At 10 thousand paths the GPU did 8 million paths/s against numpy's 85 million:
  starting a GPU job and copying results back costs more than the work.
- 64-bit math cost only about 4x here, not the 64x the card's arithmetic rate suggests: this job spends its time
  moving random numbers through the card's memory, not on arithmetic. A kernel that makes its random numbers
  inside (the planned counter-based Philox) avoids that traffic, so v0.3 sets its targets on that design and
  measures the 32-bit vs 64-bit gap again there.
- Sums of millions of 32-bit numbers were accumulated in 64-bit; the 32-bit results agree with the exact value as
  closely as the 64-bit ones.

Caveats: one simple payoff and one machine; wall-clock times on a desktop that was also running other programs.
The engines use different random streams (numpy PCG64, numba per-thread streams, cuRAND), so they agree only within
Monte Carlo error, not path by path.

**F15. Post-1950 S&P 500 history's shape lowers XX's model value by 13-24% against the simple model at the same
daily volatility (history since 1926, with the 1930s: +6% to -14%), and one era's history understated the next
era's drawdowns.** Measured 2026-10-17
(`scripts/bootstrap_study.py`, montecarlo engine v0.3 steps 1-5; S&P 500 price closes 1950-01-03 to 2026-10-09;
Ken French's daily US market total return 1926-07-01 to 2026-08-31; 1 million paths per row; the script fixed the
study's outputs before the first run, and one diagnostic column, "value, E = F", came after it).

Out of sample (build 1950-1999, test 2000-2026, 814-session windows, about 8 separate ones):

| Generator built from 1950-1999 | Test windows below its 10th / above its 90th percentile: return | ... : maximum drawdown |
|---|---|---|
| lognormal | 19.3% / 1.5% | 10.9% / 38.8% |
| bootstrap, mean blocks 21 / 126 / 504 sessions | 18.7-19.6% / 1.3% | 10.8-10.9% / 36.5-37.1% |

Ideal: 10% / 10%. The build period ran at 13.6% annualized volatility and the test period at 19.2%: generators built
from one era's history, at that era's volatility, put 2000-2026's drawdowns above their 90th percentile in 37-39% of
windows. A history bootstrap is a shape, not a forecast; its volatility has to be an input. The block length did
not fix this (it moved the median drawdown percentile from 0.66 to 0.53).

Shape alone (each history reset to the same daily mean and spread as the lognormal: XX's 2026-10-13 example, vol
16.6%, drift 3.87% a year, strike 1.279 x spot, 814 real sessions):

| Generator | P(finish above strike) | P(touch strike at a close) | S_T/S_0 10th / 50th / 90th | Value per $1 of spot, E[S_T] = F |
|---|---|---|---|---|
| lognormal (Black-76's model) | 29.0% | 49.3% | 0.740 / 1.085 / 1.590 | 0.0701 |
| S&P 500 1950-2026, blocks 21 / 126 / 504 | 28.5% / 28.9% / 27.3% | 46.5% / 45.0% / 42.8% | 0.75 / 1.10-1.11 / 1.51-1.55 | 0.0610 / 0.0575 / 0.0530 |
| US market 1926-2026, blocks 21 / 126 / 504 | 30.3% / 31.9% / 32.2% | 49.2-49.4% | 0.71-0.72 / 1.09-1.14 / 1.56-1.61 | 0.0743 / 0.0705 / 0.0604 |

Standard errors: 0.05 points on the probabilities, about 0.0002 on the values. The chance of finishing above the
strike moves little (27-32% against 29%); the value moves more, because a far out-of-the-money call lives in the upper
tail, and post-1950 S&P history at the same daily volatility has a thinner 3-year upper tail (90th percentile
1.51-1.55 against 1.59): its daily swings partly undo each other over years. History since 1926, with the 1930s,
has the opposite tilt at short blocks.

Caveats: the daily spread is matched, not the 3-year one; the option market's 16.6% is a 3-year implied volatility,
so this is not a mispricing claim, it is a statement about how daily risk adds up over years in each history.
Few separate 3-year spans exist in any history (about 23 since 1950, 31 since 1926), so the block length (a choice,
reported at three values) moves the answer as much as the history does. Price returns, demeaned: dividends do not
change the shape. A regime model and a joint volatility path are later work (v0.3.x).

**F16. The engine's GPU path kernels run XX's 814-session paths 2.4x (lognormal) to 16x (bootstrap) faster than 24
CPU threads, and held up through a 5-minute full-load stress test with no errors.** Measured 2026-10-17
(`scripts/gpu_stress_test.py`, `tests/test_mc_gpu.py`; RTX 3080 10 GB, CuPy 14.2 with CUDA 13.2; i7-13700K):

| Kernel (1 million paths x 814 real sessions, 64-bit) | 24 CPU threads | RTX 3080 | GPU / CPU |
|---|---|---|---|
| lognormal (with barrier and Brownian-bridge touch) | 0.57 billion path-steps/s | 1.36 billion | 2.4x |
| bootstrap (S&P-shaped history, mean block 126) | 1.26 billion | 19.7 billion | 16x |

Stress test: 301 s at 100% load, alternating the two kernels on new paths: 229 batches, 916 million paths, 0.75
trillion path-steps. Temperature 45-66 C (stop set at 83 C), core clock 1,935-1,965 MHz, power up to 190 W, fan up to
72%. Speed in the last minute was 2-4% below the first (lognormal 1.36 to 1.33, bootstrap 19.65 to 18.91), with the
core clock 15-30 MHz lower: a small warm-up effect, no throttling. A CPU recomputation of 2,000 paths from every batch
found 0 mismatches (bootstrap bit for bit; lognormal within 2.2e-16). Over 460 million lognormal paths, P(touch +28%
before expiry) = 0.502710 +/- 0.000023 against the exact 0.502716.

What it teaches: the bootstrap is mostly integer work (Philox) and table lookups, where a gaming GPU excels;
the lognormal turns every random number into a normal with about 30 64-bit operations, and this card does 64-bit
arithmetic at 1/64 of its 32-bit rate, so that kernel is limited by arithmetic and draws only about half the card's
power. A 32-bit lognormal kernel is the next speed step, with its accuracy measured against the 64-bit one. GPU and
CPU values agree to the last digit except about 1 in 40,000 tail normals, where NVIDIA's log rounds differently.

**F17. Path by path, XX doubles at some point in about half of all futures but ends up in about a quarter, and the
"vol follows the index" rule pulls its expected mid-life mark about 5% below today's price.** Measured 2026-10-17
(`definedtarget/xxpaths.py`, `scripts/xx_paths_study.py`; outputs fixed in the script before the run; 1 million
lognormal paths per row; XX's 2026-10-13 example, 815 real sessions; 16.6% realized and implied vol; model start NAV
26.49 against the published 26.51). The real-world drifts are assumptions, not forecasts.

| SPY drift | P(end above start) | P(end below 10% of start) | P(NAV reached 2x / 5x / 10x at some session) | P(reached 2x, ended below it) | Mean largest drawdown | P(XX beat SPY) |
|---|---|---|---|---|---|---|
| risk-neutral (mean 3.87%/yr) | 23.1% | 71.5% | 49.3% / 16.7% / 3.7% | 31.2% | 93.9% | 21.1% |
| median 7%/yr price growth | 39.3% | 54.1% | 63.5% / 29.4% / 9.0% | 30.8% | 89.2% | 36.8% |
| median 10%/yr | 51.2% | 42.2% | 72.3% / 39.7% / 14.7% | 28.1% | 85.3% | 48.5% |

With the slide rule at 1 point per -10% (F12), the end-of-life numbers do not change (the payoff ignores vol) and the
chance of touching 2x along the way falls 2.7-3.8 points (45.5% / 60.2% / 69.6%), because vol falls as SPY rises. The
risk-neutral profit chance (23.1%) matches the 23% that F13 read from the option price by a different route.

The martingale gap (the bare option: no fee, no cash; risk-neutral drift; 1 million paths, seed 2026, printed by
`scripts/xx_paths_study.py` since 2026-10-18): under constant vol the discounted mark averages to today's price, as it
must (+0.03%, +0.07%, +0.23%, +0.12% at sessions 100, 400, 700 and expiry; all within 1.1 standard errors). With the
slide rule it does not: -2.33% (SE 0.05%), -5.13% (0.13%), -2.29% (0.21%), then +0.12% at expiry. A vendor whose marks
followed this rule would show XX's mid-life NAVs below what today's option price implies, on average.

Either the rule is not how the market moves long-dated vol, or today's price embeds a dynamic that the rule leaves
out. One example is a skew that moves with the index. F12, corrected 2026-12-25, finds a slide of about 0.3, not 1.
This was the project's first open mystery. F22 and F25 answer it: a model with a random variance has no such gap.

Caveats: lognormal paths at one vol; fee taken by selling options, cash flat (sim.py's model, not the full fund
engine); no FLEX trading costs, closure or roll scenarios; touch probabilities count every session, which is not a
trading result (a sale at 2x pays the bid, after costs, on a day you must recognize).

**F18. On real S&P paths since 2007, how XX's vol is assumed to move changes its drawdowns and peaks by several
points: real VIX1Y moves 3.5 times as much as the slide rule, cushions the crashes, and trims the rallies.** Measured
2026-10-17 (`scripts/slide_rule_test.py`; outputs fixed in the script before the run; S&P 500 closes and Cboe VIX1Y,
2007-01-03 to 2026-10-09; 198 synthetic XXs started every 21 sessions, each with 815 real sessions of life, about 6
separate spans; XX's shape, cash and fee; rate and dividend yield held constant; all three markings start at
0.77 x VIX1Y on the start day, 0.77 being the design review's implied-vol / VIX1Y multiplier, an assumption).
Corrected 2026-10-18 after an independent external audit of v0.3.0: the first run gave each synthetic XX half of
XX's cash weight (0.45% instead of 0.94% at the start); the table below is the corrected run. The correction moved
drawdowns by 0.3-0.4 points, peaks by 0.01-0.03x and one touched-2x share by 0.5 points; the gaps and the
measured slide did not change:

| Marking | Largest NAV drawdown: median / 90th pct | Longest underwater (sessions): median / 90th | Highest NAV / start: median / 90th | Touched 2x |
|---|---|---|---|---|
| A constant vol | 91.2% / 99.4% | 460 / 752 | 2.67 / 6.46 | 69.2% |
| B slide rule, 1 point per -10% | 91.3% / 99.4% | 464 / 765 | 2.52 / 6.46 | 65.2% |
| C real VIX1Y x 0.77 | 83.7% / 99.3% | 464 / 757 | 2.51 / 6.47 | 70.2% |

Start by start, the largest drawdown under B and C differs by a median 3.3 points (90th percentile 13.0), and the
peak by 0.04x (0.37x); A against C: 2.7 (14.7) points and 0.07x (0.28x). The slide rule is no closer to the
VIX1Y-marked life than constant vol is. Measured on these data, 0.77 x VIX1Y rises 3.55 points per -10% of the S&P
(daily changes; 3.27 over 63 sessions), against the rule's 1.00, consistent with F12's 4.6 points for VIX1Y itself.

What it says about the F17 mystery: in the long rallies vol fell as the S&P rose, and both moving-vol markings peak
lower than constant vol (median 2.51-2.52x against 2.67x): the mechanism behind F17's mid-life gap (a cut to vol when
the option is most sensitive to it) appears on real paths too. In the crashes vol spiked and cushioned the mark
(median drawdown 84% against 91%). Which vol is right for XX's own option is still open. F12 finds that the listed
3-year strike vol moves far less than VIX1Y: about 0.3 points per -10%. An earlier version of F12 said about 1 point
(corrected 2026-12-25). The frozen hypotheses H4 and H10 test the vendor's marks directly.

Consequence for the engine's outputs: XX's path statistics (drawdowns, peaks, touches) carry a model-risk band from
the vol rule of several points; report them under at least two vol rules until H4/H10 or the v0.3.x vol model
settles it. Caveats: 2007-2023 starts include strong rallies (69% touched 2x), so these are not odds; rates were
held constant (they were near zero in 2009-15 and 2020-21); the 0.77 multiplier is assumed, not fitted.

**F19. The slide-rule effect belongs to the option, not to XX: XX, the bare SPY call inside it and the listed S&P
10,000 call of December 2029 lose the same effective leverage on up and down days and show the same mid-life
value gap.** Measured 2026-10-17 (`scripts/effective_leverage_study.py`, `xxpaths.effective_leverage`; outputs fixed
before the run; one disclosed change after it: days count only while the previous mark is at least 25% of the start,
because near-worthless bare calls have unbounded elasticity and dominated the first run; 400,000 risk-neutral paths
per row, 16.6% vol, the real calendar):

| Instrument | Slide | Effective leverage up / down days | Mid-life gap, session 400 (+/- 1 SE) |
|---|---|---|---|
| XX (cash, fee) | 0 / 1 / 3.5 points per -10% | 1.009 / 0.990; 0.895 / 0.878; 0.625 / 0.608 | -1.80%; -6.88%; -15.73% (0.2%) |
| XX's option alone | same | 1.010 / 0.990; 0.895 / 0.878; 0.626 / 0.607 | -0.19%; -5.39%; -14.47% |
| listed S&P 10,000 call, Dec 2029 | same | 1.010 / 0.989; 0.895 / 0.877; 0.623 / 0.604 | -0.19%; -5.55%; -14.97% |

Effective leverage = the realized move per 1% S&P move divided by the elasticity known at the previous close, pooled
over paths and days; 1.0 = moved as the elasticity said (curvature alone gives 1.01 / 0.99). XX's -1.80% at constant
vol is its fee and its flat cash, not the slide. With vol moving against the index, all three move about 11-12% less
than their elasticity says on both up and down days at the rule's slide, and about 38-40% less at a VIX1Y-sized slide
(F18).

What it means: the listed call is traded, so under the option price's own (risk-neutral) view its expected discounted
mark cannot fall 5% by mid-life. If its strike vol truly followed the rule, today's price would already be lower than
the constant-vol Black-76 value. The test: compare the listed call's real quotes since 2024 (the F12 data; H17 from
2026-11-01) with both readings, in the v0.3.x vol study.

**F20. The VIX family alone cannot pin down the long-run vol that a 3-year option depends on; the listed 3-year
strikes can.** Measured 2026-10-21 (`scripts/vol_identification.py`; design fixed before the run, two reporting
changes after it, both disclosed in the script; synthetic quotes only). 200 noisy copies of a 34-quote layout like
this project's data (the VIX family at 9 days to 1 year; listed calls at 6,500-10,000 for Dec-2027, Dec-2028 and
Dec-2029; XX's strikes 11,000-15,000 for Dec-2029), each fitted with the Heston model from one generic start:

| Truth (long-run vol / vol at XX's strike) | Quotes fitted | Long-run vol, 5-95% | Vol at XX's strike (10,000, 3.17 years), 5-95% | Fits converged |
|---|---|---|---|---|
| Gatheral (2006) S&P 500 fit (18.81 / 13.56) | VIX family alone (a) | 17.53 to 25.68 | 12.52 to 14.23 | 200 |
| | listed options alone | 17.90 to 20.04 | 13.34 to 13.76 | 200 |
| | both | 18.24 to 19.53 | 13.46 to 13.64 | 200 |
| Andersen (2008) Case III (30.00 / 23.55) | VIX family alone (a) | 0.00 to 63,183 | 16.25 to 29.99 (b) | 169 |
| | listed options alone | 28.55 to 32.45 | 23.38 to 23.73 | 200 |
| | both | 29.62 to 30.45 | 23.38 to 23.72 | 200 |

(a) Vol of vol and correlation fixed at the truth, because no variance-swap rate depends on them; this flatters
these rows. (b) 12 of the converged fits gave no vol at that strike.

Why: a variance-swap rate depends only on today's variance, the long-run variance and the speed of mean reversion,
and the VIX family stops at one year, so everything beyond is an extrapolation along one curve. When the term
structure is flat (Case III starts at its long-run level) the speed is not identified at all, and the long-run level
drifts with it. Adding the listed Dec-2027 to Dec-2029 strikes pins the vol at XX's strike to within 0.1-0.2 points
(5-95%), given the model. So the open question for v0.3.1 is model error (can Heston fit the listed strikes and
their dynamics at all?), not parameter noise. Where the parameters are identified, the fit's own standard errors
match the spread of the estimates (speed of mean reversion, Gatheral truth, both quote sets: spread 0.200, reported
0.212). Caveats: the noise levels (0.10 vol points for the indices; 0.10, 0.25 and 0.50 for the three expiries) are
assumptions near half a bid-ask spread, not measurements; the noise is independent and normal; the model is right by
construction.

**F21. The COS pricing method's standard reference needs two corrections for long-dated Heston options.** Found
2026-10-21 while building `definedtarget/volmodel` (tests in `tests/test_vol_heston.py` and
`tests/test_vol_pricers.py`). Fang and Oosterlee (2008), the paper that introduced the COS method:
1. Its Table 11 prints the variance of the Heston log-price with the term theta (6 e^{-kappa T} - 7); the correct
   term is theta (4 e^{-kappa T} - 5). The printed form disagrees with the numerical derivatives of the
   characteristic function (by up to 223% in our test cases), has a term of order T that no variance can have at
   short maturities, and turns negative, which matches the paper's own remark that it "may become negative". The
   corrected form equals Andersen's (2008, Table A.1) independent formula to rounding. The paper uses this value only
   to size its integration range, so its prices are unaffected.
2. Its integration range, the mean plus or minus 12 standard deviations, is too narrow for Heston's exponential tails
   at long maturities: with the correct variance it prices the December 2029 10,000 call 0.38 too low under
   Andersen's Case I (a published stress case), and 4e-5 too low at the paper's own one-year test. The package sizes
   the range instead with Chernoff's bound from the model's moment generating function, so that each tail holds at
   most 1e-15 of the probability; the COS price and an independent Lewis-Lipton integral (Andersen 2008,
   Proposition 3) then agree to about 1e-14 of the forward on every case tested.

Also: at the paper's one-year Heston test, three methods here (COS, Gauss-Legendre and scipy's adaptive quadrature
of the integral) agree with each other to 1e-14 and sit 1.6e-8 below the paper's printed reference value, which
came from a Carr-Madan run on a fixed grid; at ten years they match the paper's reference to 3.5e-10.

**F22. In the Heston model the marked option of XX does not drift, and the error of the simulation is far below a
vol point.** The script `scripts/qe_bias_study.py` measured this on 2026-10-23. Its design was fixed before the run.
It uses 16,777,216 synthetic paths for each case, the parameters of Gatheral (2006, Table 3.2), and the listed
December 2029 10,000 call. The two pricers of `volmodel.pricers` give the exact price.

The first table shows the bias of each scheme, the Monte Carlo price minus the exact price, in vol points. The
standard error is 0.0037 vol points in each case.

| Time step | Steps | QE-M | QE | Euler |
|---|---|---|---|---|
| 1 session | 795 | +0.0006 | +0.0006 | +0.0014 |
| 5 sessions | 159 | -0.0096 | -0.0091 | -0.0017 |
| 21 sessions | 38 | -0.0080 | +0.0005 | +0.0647 |
| 63 sessions | 13 | -0.0265 | +0.0407 | +0.3455 |

The second table shows the martingale identity. The price table marks the call along daily QE-M paths. The gap is
the expected value of the mark divided by the price now, minus 1.

| Checkpoint (years) | Gap | Standard error |
|---|---|---|
| 0.51 | -0.017% | 0.016% |
| 1.50 | -0.034% | 0.032% |
| 2.50 | -0.052% | 0.047% |

What it means:
- For this case (the parameters of Gatheral, a 3-year call) the QE-M scheme has no measurable bias on daily steps.
  Even on steps of 63 sessions, QE and QE-M stay within 0.05 vol points. The Euler scheme reaches 0.35 vol points on
  those steps.
- So the simulation adds no error that matters next to the uncertainty of the vol itself (F20).
- The marked option keeps its value in expectation. Each gap is within 1.1 standard errors, and each standard
  error is at most 0.05% of the price. This meets the accuracy target of v0.3.1.
- The slide rule gave a gap of -5.55% for the same option at mid-life (F19). So the drift of F17 comes from the
  slide rule, and a model with a random variance removes it.

Limits: here the model is right by construction, so the test says nothing yet about the real market. The three
checkpoints use the same paths, so their errors are correlated. Added 2026-12-25: the first bullet does not cover a
one-month forecast with the parameters of M5 or M6. There, one step per session can give a small bias (docs/MODELS.md,
section 1.14). An earlier version did not state this limit.

**F23. Under the fixed holdout the one-factor Heston model misses the accuracy target, but it describes the weekly
moves of the 3-year strike vol best.** The script `scripts/vol_holdout_study.py` measured this on 2026-10-23. The
protocol is in the script, and its commit came before any test-window number.

Stage 1 fits the VIX family (VIX, VIX3M, VIX6M and VIX1Y) from 2009-09-18 to 2019-12-31 (2,587 days). One speed
cannot fit it. The fit puts kappa at 0.147 a year and the long-run vol at 54.9%. The block bootstrap gives no upper
end for that vol: 64 of 200 refits put it above 100%. The RMSE in the fit window is 1.52 vol points for VIX and 1.41
for VIX1Y.

Out of sample (2020-01-01 to 2026-10-16), each day's VIX alone predicts the longer indices:

| Index | Model RMSE | Flat (= VIX) | VIX plus the mean spread |
|---|---|---|---|
| VIX3M | 2.27 | 2.91 | 2.03 |
| VIX6M | 3.40 | 4.90 | 3.36 |
| VIX1Y | 3.98 | 6.39 | 4.82 |

Stage 2 fits the smile to 157 listed trades of the December 2029 calls (2024-06-14 to 2025-06-30). Variant B, the
primary, takes the long-run level from the trades: long-run vol 70.4%, eta 1.14, rho -0.85, in-sample RMSE 0.42
vol points. Variant A keeps the level of stage 1.

The accuracy target uses 54 days of the 10,000 strike, from 2025-07-01 to 2026-09-30:

| Prediction | RMSE (vol points) | Mean error (vol points) |
|---|---|---|
| Model B (primary) | 1.39 | -1.20 |
| Model A | 1.32 | -1.12 |
| Constant 16.6% | 1.35 | +0.68 |
| Sticky strike plus the change of VIX1Y | 1.82 | -1.01 |
| 0.77 x VIX1Y | 2.10 | +1.59 |
| Slide rule (1.0 point per 10% fall) | 3.62 | -3.12 |

The verdict is MISS. Model B is inside the 1.5-point target, but the constant 16.6% is better. Most of the error of
B is a bias of -1.20 points. The constant comes from the marks of October 2026, so it knows the level of the test
window in advance. The protocol named this benchmark, so the verdict stands.

The mystery test compares weekly changes of the traded vol with the change that each reading predicts (test window,
54 pairs):

| Reading | RMSE of the change error | Slope of traded on predicted (SE) |
|---|---|---|
| Fitted dynamics (B) | 0.27 | 0.71 (0.18) |
| Sticky strike (no change) | 0.30 | - |
| Slide rule | 0.34 | 0.19 (0.24) |
| Change of VIX1Y | 0.72 | 0.11 (0.05) |

The belief probe regresses ln(iv / VIX1Y) on ln(VIX1Y): the slope is -0.67 (SE 0.10) on 124 days, and -0.61 (SE 0.10)
at weekly spacing. These errors treat the days as independent. With an error that allows for serial correlation, the SE
of -0.67 is 0.16 (added 2026-12-25).

What it means:
- The 3-year vol at the strike of XX moves about 0.11 points for each point of VIX1Y in the test window. Over the full
  history it moves 0.17 (an earlier version gave only the test window). In relative terms it moves about a third as
  much as VIX1Y. A fixed multiple of VIX1Y, such as the 0.77 rule, overstates its moves.
- The fitted dynamics explain the weekly moves best. This agrees with frozen prediction H20: at 3 years the fixed
  strike vol moves little when the index moves.
- The level is the problem. One-factor Heston cannot fit the VIX family, and its long-run level has no upper bound.
  So the model predicts the level of the 3-year vol with a bias. The two-factor model (v0.3.1, step 5) must fix this.

Limits: 54 test days of thin trading; the last trade is not at the close; 25 of the 54 weekly pairs span more than
one week (on one-week pairs the dynamics give 0.25 and a slope of 0.79); the VIX family drops strikes at two zero
bids; F12 saw these trades before the protocol.

Data versions (added 2026-12-25): F23 and F24 use the Cboe files that the project saved from 2026-10-17 to 2026-10-22,
with a common end of 2026-10-16. The first run manifests named no input files. A new run on the same files gives the
same output, and its manifest names each file.

**F24. The two-factor Heston model passes the accuracy target under the fixed holdout. But its error grew during the
test window: from 0 in the first quarter to -1.8 points in the last. Its slow factor does not revert.** The script
`scripts/vol_twofactor_study.py` measured this on 2026-10-23. The protocol is in the script, and its commit came
before any two-factor number from a test window.

The text changed on 2026-12-25, after an independent audit. The numbers of the study and its verdict did not.

What an earlier version said, and why it changed:
- It called the error "a bias of -0.96 points". That is the mean of an error that grew (the table by quarter below).
- It gave standard errors that were too small, because it treated the weeks as independent.
- It said that "the two-factor dynamics move by the right amount". That came from the test window only.
- It said that "both models make the 3-year vol move a little less with VIX1Y than the market does". With a correct
  standard error the data do not show this.
- It said that the smile needs "about twice the vol of variance that the indices show". That holds against the indices
  of 2009 to 2019 only.

One thing changed from F23: the variance model. It now has two independent square-root factors, with one eta and
one rho for both, and the variances of each day at 0 or above. The data, the windows, the trades, the benchmarks
and the pass rule are those of F23.

Stage 1 fits the VIX family from 2009-09-18 to 2019-12-31 (2,587 days). Three starts give the same fit:
- The fast factor has a speed of 5.10 a year (a half-life of 50 days) and a long-run vol of 16.2%. The bootstrap
  band (5-95%) of that vol is 15.4% to 16.8%.
- The slow factor's speed goes to its floor in all 200 bootstrap refits, so the slow factor does not revert. Its
  drift is 0.0173 a year in variance units (0.0144 to 0.0228). A slow speed of 0.1 costs 14% more fit. 175 of the 200
  refits converged, and the bands over those 175 are almost the same.
- The RMSE in the fit window is 0.64 vol points for VIX and 0.74 for VIX1Y. One factor gave 1.52 and 1.41.
- The fast variance is 0 on 24% of the fit days. It is 0 on 179 of the 474 trade days and on 30 of the 54 test days.
  On those days the fast factor carries no shock.

Out of sample (2020-01-01 to 2026-10-16), VIX and VIX3M alone predict the longer indices (RMSE, vol points):

| Index | Two factors | One factor | Flat (= VIX3M) | VIX3M plus the mean spread |
|---|---|---|---|---|
| VIX6M | 1.15 | 2.43 | 2.11 | 1.52 |
| VIX1Y | 1.81 | 3.24 | 3.79 | 3.27 |

Stage 2 fits the smile to the same 157 trades as F23. The primary variant B2 takes the slow drift from the trades:
0.0195 a year (SE 0.0086), eta 1.31, rho -0.78, in-sample RMSE 0.40 vol points (F23's model: 0.42).

The accuracy target uses the 54 days of F23:

| Prediction | RMSE (vol points) | Mean error (vol points) |
|---|---|---|
| Two factors B2 (primary) | 1.25 | -0.96 |
| Two factors A2 (slow drift from the indices) | 1.24 | -0.94 |
| Two factors C2 (eta from the indices; a diagnostic) | 1.01 | -0.56 |
| One factor B (F23; reproduced) | 1.39 | -1.20 |
| Constant 16.6% | 1.35 | +0.68 |
| Sticky strike plus the change of VIX1Y | 1.82 | -1.01 |
| 0.77 x VIX1Y | 2.10 | +1.59 |
| Slide rule (1.0 point per 10% fall) | 3.62 | -3.12 |

The verdict is PASS. B2 is inside the 1.5-point target and below each benchmark. It is closer than F23's model on 52
of 54 days. B2's mean error is -0.96 points. B2's RMSE stays at 1.25 with the fast level at either end of its
bootstrap band.

The slide rule uses the first version of F12. With a slide of 0.3 or 0 its RMSE is 2.55 or 2.10, so the
verdict does not depend on that correction.

The error is not steady. This table splits the test window by quarter (vol points; added 2026-12-25):

| Quarter | Days | B2 mean error | B2 RMSE | RMSE of the constant 16.6% |
|---|---|---|---|---|
| 2025 Q3 | 11 | 0.00 | 0.10 | 2.23 |
| 2025 Q4 | 7 | -0.11 | 0.22 | 1.69 |
| 2026 Q1 | 6 | -0.56 | 0.59 | 1.45 |
| 2026 Q2 | 11 | -1.29 | 1.41 | 0.71 |
| 2026 Q3 | 19 | -1.76 | 1.77 | 0.50 |

- On the first 27 test days B2's RMSE is 0.38, against 1.83 for the constant. On the last 27 days it is 1.72, against
  0.53.
- So the pass depends on the days of 2025. On the 18 test days of 2025 the RMSE is 0.16. On the 36 days of 2026 it is
  1.52, against 0.80 for the constant.
- The error grew while the index rose and the strike went from about 1.39 to 1.16 times the forward. The cause is open.
- The registered verdict stays PASS, because the rule came before the numbers. The frozen text of FC2 says that M5 is
  0.96 points too low. In the last quarter before the freeze it was 1.76.

The noise. A check added after the run (not in the protocol) uses standard errors from 36 weekly blocks. Against F23's
model, the mean difference of squared errors is -0.38 (SE 0.05). Against the constant it is -0.25 (SE 0.57). But the
weeks are not independent, so these two errors are too small.

With errors that allow for serial correlation (added 2026-12-25), the SE is 0.10 against F23's model. The SE against
the constant is about 1.3 (1.0 to 1.7 by method).

These two errors are still too small, because 54 days are a short sample. The daily gap to the constant has a
correlation of 0.94 from one test day to the next.

`scripts/serial_errors.py` makes series with this correlation and a known truth. On 54 such values an interval of 1.96 errors (lag 10) holds the truth 52% of the time, not 95%. The error
is 0.38 of the true one. For a slope the share is 61%. On 36 weekly values with an error that treats them as independent
it is 22%.

So the pass over the constant is well within the noise. The gain over F23's model does not rest on its error.
B2 is closer than that model on 52 of the 54 test days and on all 30 closes after the freeze.

After the freeze (exploratory, about two months, one sell-off). On 30 closes from 2026-10-26 to 2026-12-21 the target
is the mid quote of the listed call. B2's RMSE is 1.20 with a mean error of -1.18, and the RMSE of the constant is
0.40. B2 is closer on 1 of the 30 days. This changes no verdict.

The weekly mystery test (test window, 54 pairs): B2's change error is 0.27, the same as F23's model. Its slope is 0.95
(SE 0.26), against 0.71 (SE 0.18) for F23's model. On the full history of 97 pairs, B2's slope is 1.29 (SE 0.18). A
later check takes the price, the S&P 500 and the four indices at the time of the last trade. It gives 0.83 (SE 0.18)
on the test window and 0.51 (SE 0.13) on 96 pairs of the full history. So the data do not settle whether the model's
weekly moves have the right size.

The belief-probe slope is -0.84 (SE 0.03) for B2 and -0.83 (SE 0.04) for F23's model; the traded slope is -0.67 (SE
0.10). With errors that allow for serial correlation, the SE is 0.05 for B2 and 0.16 for the trades. The difference is
-0.17 (SE 0.12). So the data do not show that the model moves less with VIX1Y than the market does.

The vol of variance. The time series of the indices gives eta 1.07 for the fast factor, 0.32 for the slow factor and
0.73 for both (weekly). Daily steps give 1.28, 0.30 and 0.86, which shows the index noise. The smile needs 1.31 (SE
0.23).

In a diffusion model the two must be equal, because a change of measure does not change the diffusion. With eta
held at 0.73 (C2), the fit to the trades is worse (0.40 to 0.48), and the test error is lower (1.01). C2 is a
diagnostic named in the protocol. It does not change the verdict, and one test window cannot show that it is better.

The size of the gap depends on the period (added 2026-12-25; one eta for both factors, weekly, 5-95% in brackets):

| Period of the indices | Eta for both | Fast factor |
|---|---|---|
| 2009 to 2019 | 0.73 (0.54 to 0.88) | 1.07 |
| 2020 to 2026-10-16 | 1.27 (0.53 to 1.80) | 2.16 |
| 2020-07-01 to 2026-10-16 | 0.60 (0.46 to 0.72) | 1.18 |

The slow factor gives about 0.3 in each of these periods, far below 1.31. So one eta for both factors does not fit both
sources.

What it means:
- The second factor removes most of the term-structure error. The fast factor carries the moves of the short
  tenors and loses half of a shock in 50 days. The slow factor carries the level.
- The VIX family from 2009 to 2019 shows no reversion of the slow factor under the pricing measure. A long-run
  level beyond 1 year is therefore not in the data. The slow drift carries the long end, and the 3-year trades set it.
- The model is the first in this project that predicts the 3-year strike vol from the VIX family and passes the target.
  But in the last quarter of the test window, and after the freeze, a constant 16.6% was closer.
- The misfit is mostly in the slow factor, which moves much less in the indices than the smile needs. A separate eta
  for each factor, a jump in the variance, or a level-dependent vol of variance (Gatheral 2006, ch. 8) could change
  this. That is a question for later work, not a fit to tune now.

Limits: 54 test days of thin trading. F23's model used the test window once before. The shared eta and rho, the form
of the fit and the free slow drift came after F23. The protocol states each choice and the two fit-window drafts that
came before it. The floor of the slow speed (1e-6 a year) is a model choice. The data limits of F23 apply.

No option in the fit tests the far left tail of the model (F25). The repository does not hold the scripts of the
checks added on 2026-12-25, because they read private data. It holds the estimator of their errors
(`scripts/serial_errors.py`).

**F25. The dynamics model marks XX along its own paths, and the study finds no drift in the marks. Under it, a buyer at
the published NAV ends above that NAV more often than under constant vol, but reaches 5x or 10x less often.** The
script `scripts/xx_dynamics_study.py` measured this on 2026-10-24. The text changed on 2026-12-25, after an independent
audit. The numbers of the study did not.

What an earlier version said, and why it changed:
- It said that "the model meets the whole target of v0.3.1". M5 misses the registered target on precision (see the two
  identities).
- It gave P(beats SPY) and did not say that the number counts paths on which SPY loses about 99%.
- It did not say that M6 fails to price the indices that set its state.
- It said that a rise of the vol "decays within two to three quarters". Only the rise after a fall of 20% or more lasts
  that long. It also gave the table of the vol crush with no standard error.

The study uses the example of F17 (2026-10-13, the risk-neutral drift). The state of that day comes from its VIX
family (VIX 15.27, VIX3M 17.96, VIX6M 19.92, VIX1Y 21.66). The vol of the model at XX's strike is 15.59% for M5 and
16.71% for M6; the mark had 16.6%. So the model NAV at the start is 23.96 (M5) and 26.76 (M6), against 26.51
published. XX is marked each session at the price of the model itself.

| Marking | P(end > start) | P(end < 10% of start) | P(reach 2x / 5x / 10x) | Mean largest drawdown | Median longest underwater (sessions) | P(beats SPY) | P(end > 26.51, the published NAV) |
|---|---|---|---|---|---|---|---|
| Constant vol 16.6% (F17) | 23.1% | 71.5% | 49.3% / 16.7% / 3.7% | 93.9% | 628 | 21.1% | 23.1% |
| Slide rule (F17) | 23.1% | 71.5% | 45.5% / 16.4% / 3.7% | 93.8% | 639 | 21.1% | 23.1% |
| Dynamics model M5 | 29.4% | 63.0% | 47.8% / 10.2% / 1.2% | 89.3% | 528 | 26.9% | 28.4% |
| Dynamics model M6 | 32.6% | 57.7% | 45.5% / 7.7% / 1.0% | 85.6% | 492 | 30.1% | 32.7% |

The rows of F17 use 1 million paths and give the numbers of F17 again. M5 and M6 use 200,000 paths, so their
probabilities have a standard error of about 0.1 points.

P(beats SPY) counts paths on which SPY loses about 99% and XX's cash wins. This is 0.6 points of the 26.9% for M5 and
1.6 points of the 30.1% for M6. Without these paths the numbers are 26.4% and 28.6%.

**M6 does not price the indices that set its state** (added 2026-12-25). Its slow drift is 0.0126 a year in the
states, from the indices. It is 0.0738 a year in the prices and the paths, from the trades. For M5 the two are 0.0173
and 0.0195. On 2026-10-13 the indices of each model are:

| Source | VIX | VIX3M | VIX6M | VIX1Y |
|---|---|---|---|---|
| Observed | 15.27 | 17.96 | 19.92 | 21.66 |
| M5 | 15.40 | 17.90 | 19.91 | 22.09 |
| M6 | 16.12 | 19.95 | 23.41 | 27.93 |

From 2009-09-18 to 2026-10-16 the one-year index of M6 is too high on every day, by 6.0 points on average. The mean
gap of M5 is +0.3. So read the M6 rows here and in F26 as a sensitivity.

The martingale gap of the bare option (the discounted mark divided by the price now, minus 1) at sessions 100, 400
and 700 is -2.33%, -5.13% and -2.29% for the slide rule (SE 0.05% to 0.21%). For M5 it is +0.03%, -0.23% and -0.79%
(SE 0.12% to 0.39%), and for M6 -0.03%, -0.16% and -0.43% (SE 0.11% to 0.37%). Each gap of the model is within 3 SE.

The two identities of the accuracy target, for the dynamics model:
1. The Monte Carlo price of XX's option at expiry (100 million paths, daily steps) against COS: the bias is +0.005%
   for M5 (SE 0.021%) and -0.025% for M6 (SE 0.019%). Both pass: within 3 SE, and below 0.1%.
2. The discounted mark at 12 checkpoints (sessions 67 to 804, 16 million paths): every gap is within 3 SE, for both
   models. The SE stays at most 0.05% for M6. For M5 it reaches 0.050% at session 804, just above the limit.

So M6 passes both identities. M5 passes the first and shows no gap in the second, but it misses the precision limit at
one checkpoint. M5 misses the registered target on precision, not on a gap.

The vol crush. The table gives the median change of the model's vol at XX's strike from day 0, in vol points, on
paths that are at least 10%, 15% or 20% down at session 63:

| Marking | Down 10% or more: sessions 63 / 126 / 252 | Down 15% or more | Down 20% or more |
|---|---|---|---|
| M5 | +2.45 / -0.92 / -1.77 | +6.12 / +0.77 / -1.08 | +9.51 / +3.83 / +0.02 |
| M6 | +2.49 / -1.56 / -1.99 | +4.44 / -0.62 / -1.31 | +6.92 / +1.04 / -0.25 |
| Slide rule | +1.00, and no decay | +1.54, and no decay | +2.12, and no decay |

Each median has a standard error (added 2026-12-25). It is 0.04 to 0.10 points for falls of 10% or more, 0.07 to 0.2
for 15% and 0.05 to 0.3 for 20%. With 1.2 million paths the last column is +9.2 / +3.6 / 0.0 (M5) and +6.6 / +1.0 /
-0.3 (M6).

What it means:
- The marks of the model do not drift, so the drift of F17 comes from the slide rule. F24 and M5's miss of precision
  above say how far the model meets the accuracy target.
- At the published NAV, the buyer ends above it on 28% (M5) to 33% (M6) of the paths, against 23% under constant vol.
  The model also reaches 5x and 10x much less often. Both come from the skew: a negative skew puts more probability
  just above the strike and less far above it (the price of a digital option is the Black-76 digital minus vega
  times the slope of the skew).
- In a large fall the model raises the vol at XX's strike. Then the rise decays: the fast factor loses half of a shock
  in 50 days. The slide rule keeps its 1 to 2 points to expiry.
- After a fall of 10% or more, the median rise is gone one quarter later. After a fall of 20% or more, the rise for M5
  is about 9 points. It is about 4 one quarter later, and about 0 after nine months. For M6 about 1 point remains one
  quarter later.
- F26 finds a 63-session slide near 0 for M5 on real paths. In the many small moves the skew wins, and in the few
  large falls the variance wins.
- The drawdowns are smaller and shorter under the model (mean 89% against 94%), measured from the model's own NAV
  at the start.

Limits: the risk-neutral drift only, and one start state. The parameters of M5 and M6 are fitted, with the misfits of
F24. The table grid left 0.22% (M5) and 0.72% (M6) of all marks outside, and COS priced those exactly. Black-76 at
the instantaneous vol marks the last 4 sessions. 200,000 paths for the two rows of the model.

The left tail is a limit too (added 2026-12-25). By expiry the model gives a fall of SPY of 50% or more a probability
of 6.3% (M5) and 9.5% (M6). For a fall of 90% or more it gives 1.4% and 3.2%. A constant vol of 16.6% gives 0.5% for
the first and 0 for the second. These are risk-neutral odds, not forecasts.

No option in the fits tests this tail. The strikes run from 1.19 to 2.15 times the forward for M5, and from 0.90 to
2.15 for M6.

**F26. On real paths from 2009 to 2026, the dynamics model puts the 3-year vol at XX's strike near 0.77 x VIX1Y on
average. Over 63 sessions M5 hardly raises that vol in a fall (0.1 points per 10% fall), except in the large fall of
spring 2020. From day to day it raises it by 1.4 points per 10% fall. M6 lowers it.** The script
`scripts/marking_d_study.py` measured this on 2026-10-23.

The text changed on 2026-12-25, after an independent audit. The numbers of the study did not.

What an earlier version said, and why it changed:
- It said that the model "reacts too little" to a fall. It compared a 63-session slide of the model with a
  trade-to-trade slide of the listed call, and that slide was too high (F12). On equal terms this is not true for M5.
  It is true for M6.
- It said that the model "gives XX more upside in rallies". Most of that comes from a lower NAV at the start.
- It said that the model and 0.77 x VIX1Y "agree on the level of the 3-year strike vol on most days". That holds only
  for a new 3-year strike and a tolerance of 20%.

The lives are those of F18: a synthetic XX starts at every 21st session, with 815 sessions of real S&P 500 closes
ahead. This study uses the 166 lives from 2009-09-18 on, because each session needs all four indices. That is about
5.3 separate spans. Five markings price the same lives. A, B and C are those of F18. D5 and D6 use the price of the
FC2 models M5 and M6 at the state of each day, which comes from the four indices of that day.

| Marking | Largest drawdown: median / p90 | Longest underwater (sessions): median / p90 | Highest NAV / start: median / p90 | Share that touched 2x |
|---|---|---|---|---|
| A constant vol | 89.3% / 99.4% | 437 / 662 | 2.97 / 6.89 | 75.3% |
| B slide rule (1 point per 10% fall) | 89.8% / 99.4% | 455 / 688 | 2.81 / 6.89 | 72.3% |
| C 0.77 x VIX1Y of each day | 82.5% / 98.5% | 458 / 702 | 2.88 / 6.89 | 75.3% |
| D5 dynamics model M5 | 89.8% / 98.4% | 454 / 668 | 3.58 / 6.70 | 80.7% |
| D6 dynamics model M6 | 93.5% / 98.8% | 458 / 668 | 3.34 / 6.30 | 79.5% |

**The level.** Over every life-session, take the vol of the model at the strike divided by 0.77 x VIX1Y. This ratio
has a median of 1.01 for D5 (5-95%: 0.70 to 1.61) and 1.06 for D6 (0.64 to 1.78). These medians mix all remaining
maturities. For D5 the median is 0.96 with more than 2.2 years left and 1.19 with less than one year.

For a new 3-year strike the model's vol is 0.93 times (M5) and 0.99 times (M6) 0.77 x VIX1Y at the median. It is within
10% on 46% (M5) and 42% (M6) of the days, and within 20% on 80% and 75%. Over all life-sessions M5 is within 10% on 29%.

**The slide.** This table gives the vol points per 10% fall of the S&P 500 for each marking:

| Marking | Daily | 63 sessions |
|---|---|---|
| C 0.77 x VIX1Y | 3.71 | 3.23 |
| D5 | 1.41 | 0.09 |
| D6 | -0.43 | -1.67 |

The daily 1.41 for D5 mixes all maturities down to one day. In the first 252 sessions of each life it is 0.7.

**The listed call on equal terms** (added 2026-12-25). This table has the listed December 2029 10,000 call and the two
models on the same days. Each price has the index at the time of the trade (F12). It gives points per 10% fall, with
errors that allow for serial correlation:

| Pairs of trades, 2024 to 2026 | Listed call (SE) | M5 (SE) | M6 (SE) |
|---|---|---|---|
| Consecutive trades | +0.3 (0.2) | +0.6 (0.2) | 0.0 (0.2) |
| Weekly | -0.05 (0.2) | +0.5 (0.2) | -0.2 (0.2) |
| About 63 sessions | +0.3 (0.1) | +0.15 (0.1) | -0.3 (0.1) |

- M5 reacts more than the listed call between trades (by 0.3, SE 0.1) and at weekly spacing (by 0.5, SE 0.1). At 63
  sessions the data do not establish a difference (0.13, SE 0.09).
- M6 reacts less, by 0.3 (SE 0.1) between trades and by 0.6 (SE 0.1) at 63 sessions.
- The errors at 63 sessions are about half of the true ones, because the pairs overlap (F12 gives the check).
- 0.77 x VIX1Y moves by 3.6 points between trades and by 2.6 at 63 sessions. So it moves about ten times as much as
  the listed call.

**The size of the fall** (added 2026-12-25). The table gives the median change of the strike vol over 63 sessions, in
vol points:

| Change of the S&P 500 over 63 sessions | M5 | M6 | 0.77 x VIX1Y |
|---|---|---|---|
| A fall of 0 to 10% | -0.4 | -1.1 | +1.4 |
| A fall of 10% or more | +1.3 | -1.7 | +5.9 |
| A fall of 20% or more (one episode, spring 2020) | +9.5 | +4.3 | +13.9 |

**After the freeze** (exploratory, about two months, one sell-off). On 30 closes from 2026-10-26 to 2026-12-21 the
slide per 10% fall is -0.2 (SE 0.35) for the mid quote of the listed call. It is +0.8 (SE 0.14) for M5 and -0.3 (SE
0.13) for M6.

From 2026-10-27 to 2026-12-15 the S&P 500 fell 10.7%. The listed vol fell 0.8 points, M5 fell 0.6 and M6 fell 1.7.
Some of these closes also feed frozen hypotheses. Those verdicts come from their own fixed rules, and this note changes
none of them.

What it means:
- In the model, a fall moves the fixed strike further out of the money, down a steep skew. Over 63 sessions this cancels
  most of the rise of the variance, except in a fall as large as that of spring 2020. M6 has a steeper skew (eta 2.48).
- The first table does not show more upside for the model. The median highest NAV is 3.58 times the start under D5,
  against 2.88 under C. But the NAV of D5 on the start day is 12% below that of C at the median.
- In units of C's start NAV the median peak is 3.02 (D5) and 3.11 (D6), against 2.88 (C). Life by life, the median
  ratio to the peak of C is 1.01 (D5) and 1.03 (D6). In the same units, 77% (D5) and 78% (D6) of the lives touch 2x,
  against 75%.
- In falls, C gives a cushion (the spike of VIX1Y lifts the mark; F18). The model's median drawdowns are not smaller
  than those of constant vol.
- Read the D6 rows as a sensitivity: M6 does not price the indices that set its state (F25).

Limits: 166 overlapping lives in about 5.3 separate spans, in one long rise of the market. That rise has five falls of
about 19% or more (closing levels): 2011 (-19.4%), 2018 (-19.8%), 2020 (-33.9%), 2022 (-25.4%) and 2025 (-18.9%).

The rate and the dividend yield stay constant. The term structures saw part of this history (M5 the indices to 2019,
M6 to 2026). So D is not out of sample. The listed call has trades from 2024 on only. The repository does not hold the
scripts of the parts added on 2026-12-25, because they read private data.

**F27. In one sell-off, the mark of XX stayed near the listed 3-year call. The listed quotes were too wide to show
whether the mark moves less or more than the market on large days.** The script `scripts/xx_vs_listed_study.py`
measured this on 2026-12-24 (UTC).

This study is exploratory. It has one sell-off and 40 closes. These closes also feed frozen hypotheses, and the study
changes no band, convention or verdict. The dates of the top (2026-10-30), the low (2026-12-15) and the end
(2026-12-21) were known from the start.

The script holds a protocol from before the first run. It also holds a section from after an independent review of that
run. This text marks each result of that section "after the look". The choice of those checks came with the
results known, so the checks can weaken a claim but not make one.

The twin is the listed S&P 500 call with strike 10,000 and expiry 2029-12-21. The study moves its mid vol to the
strike of XX's option. The gap is the vol of XX's mark minus this listed vol.

A large day moves the S&P 500 by 1% or more. Each daily average has the sign of the index move. So a value below 0
means that the mark moved less than the listed call. The ranges are 90% t intervals. In made-up samples they held the
truth about 87% to 93% of the time.

| Average over large days | On the day | On the next day | Both days | Large days |
|---|---|---|---|---|
| Change of the gap (vol points) | -0.19 ± 0.13 | +0.08 ± 0.14 | -0.17 ± 0.15 | 15 / 16 / 14 |
| The same change (% of NAV) | -2.4 ± 1.6 | +1.0 ± 1.8 | -2.0 ± 2.2 | 15 / 16 / 14 |
| After the look: only half-spreads up to 1.0 point | -0.08 ± 0.11 | +0.02 ± 0.10 | -0.06 ± 0.15 | 11 / 13 / 9 |
| After the look: gap to the Dec-2028 10,000 call | +0.01 ± 0.09 | +0.10 ± 0.09 | +0.13 ± 0.10 | 14 / 15 / 13 |
| Change of the premium (% of NAV) | +0.15 ± 1.05 | +0.18 ± 0.99 | +0.33 ± 1.27 | 21 / 21 / 21 |

The five questions:
1. **Does the mark track the listed call?** Nearly. The median gap is -0.1 vol points, and the median half-spread of
   the listed quote is 0.4 points. The gap stayed within that half-spread of its median on 36 of 40 closes. That is
   exactly the 90% limit of the protocol, and 2 of 11 sensitivities fall below it (89%). The quotes are too noisy to
   show a drift: the test finds a random walk of 0.1 points a day in only 23% of samples.
2. **Is the mark slower or flatter?** This sample cannot show it. The rule of the protocol gives the word "flatter" in
   vol points. The same rule gives no word in % of NAV, and in 5 of 11 sensitivities the intervals give no word. The
   next section shows that the word comes from days with wide quotes. The sample also cannot show whether the
   mark catches up on the next day.
3. **Does the premium jump and come back?** The sample shows no such pattern. The mean discount to NAV was 1.7% at the
   close of large falls, 1.2% at the close of large rises and 0.7% on other days. Part of it is a difference in time
   (see below).
4. **Does the model predict NAV on large days?** Only to 3% or 4% of NAV. With the mid of the Dec-2029 call the error
   does not fall, but that mid is noisy. In 2 of 11 sensitivities it does fall. After the look, the vol change of
   the Dec-2028 call cut the error from 4.2% to 2.5% of NAV on 14 large days.
5. **What did each holder get?** At the listed mid, XX kept more in the fall, and the listed call gained more in the
   rebound. See the tables of holders and of the bridge.

**The width of the quotes (after the look).** The half-spread of the Dec-2029 call has a median of 0.42 points, a 90th
percentile of 0.95 and a maximum of 3.08. One quoted spread was 60% of its mid. On the 8 large-day changes with
the tighter quotes, the change of the gap was -0.06 ± 0.11. On the 7 with the wider quotes it was -0.33 ± 0.26. Large
moves and wide quotes come together, so this split alone cannot exclude a true effect.

**The second benchmark (after the look).** The Dec-2028 10,000 call has a median half-spread of 0.20 points. Against
this call the mark shows no difference on the day. Over two days the mark moved more, not less. But that call has one
year less to run, so its vol should move more than a 3-year vol. This lifts the values in that row, and it can hide a
small effect in the other direction.

The error of the NAV prediction on large days, as actual minus predicted return in % of NAV:

| Prediction from the previous close | RMSE, 21 large days | Mean, 13 falls / 8 rises | RMSE, 15 large days with listed quotes |
|---|---|---|---|
| Elasticity times the SPY move | 3.2 | +1.6 / -0.7 | 3.6 |
| ... plus gamma | 3.3 | +1.0 / -1.6 | 3.7 |
| ... plus time, rates and the dividend | 3.7 | +2.2 / -2.0 | 4.1 |
| Full repricing at the old vol | 3.7 | +2.1 / -2.0 | 4.1 |
| Full repricing with a slide of 1.0 point per 10% fall | 2.9 | 0.0 / +1.1 | 3.3 |
| Full repricing with the Dec-2029 vol change | (no quote on 6 days) | | 4.2 |

After the look, the same comparison by quote width and by call (RMSE on large days):

| Sample | Old vol | With the Dec-2029 change | With the Dec-2028 change |
|---|---|---|---|
| 8 changes with the tighter Dec-2029 quotes | 3.92 | 2.55 | |
| 7 changes with the wider Dec-2029 quotes | 4.24 | 5.49 | |
| 13 changes with both calls | 4.35 | 4.44 | 2.57 |

Over the whole fall NAV lost 47.8%. The elasticity of the first day gives -54.1%, gamma brings it to -45.0%, and full
repricing at the old vol gives -49.8%. With the Dec-2029 vol change it gives -53.9%.

What $1 became, with no commission and no tax:

| Holder | Fall, 10-30 to 12-15 | Rebound, 12-15 to 12-21 | Both | First to last listed close, 10-19 to 12-21 |
|---|---|---|---|---|
| XX at NAV | 0.52 | 1.43 | 0.74 | 0.63 |
| XX at the market price | 0.51 | 1.46 | 0.75 | 0.63 |
| XX after half the median spread each way | 0.50 | 1.43 | 0.73 | 0.62 |
| Listed call at mid | 0.46 | 1.57 | 0.72 | 0.62 |
| Listed call, bought at the ask and sold at the bid | 0.39 | 1.40 | 0.64 | 0.57 |
| SPY with dividends | 0.91 | 1.07 | 0.97 | 0.96 |

The bridge from the listed call to XX, in log points times 100 (the steps add up, apart from rounding):

| Step | Fall | Rebound | Both | 10-19 to 12-21 |
|---|---|---|---|---|
| Listed call at mid | -78.4 | +45.1 | -33.2 | -47.8 |
| Strike and expiry | +1.6 | -1.5 | +0.1 | +0.3 |
| Mark of XX against the listed mid | +10.7 | -7.5 | +3.2 | +0.9 |
| Cash and fee | +0.9 | -0.7 | +0.2 | +0.4 |
| Market price against NAV | -1.6 | +2.3 | +0.7 | +0.7 |
| Half the spread each way | -1.8 | -2.3 | -1.9 | -1.8 |
| XX after spreads | -68.5 | +35.4 | -30.8 | -47.2 |

XX at NAV minus the listed call at mid, in points of return, over all pairs of closes that far apart (the spans
overlap):

| Span | Lowest | Median | Highest | Spans |
|---|---|---|---|---|
| 5 sessions | -17.1 | +1.3 | +9.5 | 30 |
| 10 sessions | -6.4 | +1.4 | +12.4 | 26 |
| 20 sessions | -17.8 | +3.1 | +8.4 | 19 |
| From 10-19 to each later close (after the look) | -5.0 | +1.4 | +7.7 | 35 |

The lowest values for 5 and 20 sessions start from one close with a listed quote 43% of its mid wide.

What it means:
- From the first listed close to the last, XX and its twin at mid gave nearly the same result. The difference is 1.0
  point of return. The end date was known, and other end dates give -5.0 to +7.7 points.
- The path was different at the listed mid. In the fall the step "mark against the listed mid" helped XX, and in the
  rebound it cost XX. The study cannot assign this step to one side: it holds each move of the mark and each move
  or error of the listed mid.
- After the look, the second benchmark does not show this step. In the fall the gap to the Dec-2029 call rose by 0.76
  points, and the gap to the Dec-2028 call rose by 0.05.
- The step is also inside the listed quotes. It is 10.7 log points in the fall. The listed bid/ask spread takes 15.2
  over the same span (from the values before rounding).
- F11 and the first version of F12 predicted that the mark moves more than the listed call on large days. This sample
  does not confirm that prior, and it does not refute it. The correction of F12 (2026-12-25) also makes the prior
  weaker.
- The listed bid/ask spread took the listed holder from 0.46 to 0.39 in the fall. That spread is the quote just after
  the close. The spread of XX is a 30-day median. They measure different things, and a real order can fill between the
  quotes.
- A model with the vol of the previous close misses NAV by about 3% to 4% on a large day. A slide of 1.0 point per 10%
  fall has the lowest error in the first table. It overstates the damping in the rises. The study has no test of these
  differences in error.

**The clock (after the look).** The marks do not fit the 16:00 close. The SPY level inside the issuer's deep SPY calls
fits SPY 15 minutes after the close. The daily changes differ by 0.03% RMS at that time and by 0.21% at the close (37
changes).

XX's own mark probably uses the same time, but the evidence is weaker. With SPY at 16:15, the error of full
repricing falls from 3.0% to 2.6% of NAV (40 changes). The listed quotes are from 16:02 to 16:14, so most of them come
before the mark, not after it. Three effects follow:
- The vol of XX's mark shifts by 0.07 points RMS, and by 0.28 at most.
- The premium compares a 16:00 price with a NAV from about 16:15. With NAV moved back to the close, the RMS premium
  falls from 2.5% to 2.2%. The mean discount at the close of large falls goes from 1.9% to 1.5% (11 closes).
- The clock alone does not explain the word "flatter". With both sides at their own time, the change of the gap on the
  day stays at -0.19 ± 0.15 points. With only the mark at 16:15 it is -0.15 ± 0.17, and the rule gives no word.

What this cannot tell you:
- It cannot tell you about the next sell-off. The intervals cover the noise inside this one. For sell-offs, n = 1.
- It cannot separate falls from rises well. There are 9 large falls and 6 large rises with a listed change, and 3 of
  the 5 closes without a quote were large days.
- It cannot see the method of the pricing vendor. "The mark" can be a model value, a quote or the adviser's fair value.
- It cannot tell a true premium from an old trade. The closing price of a thin ETF can be stale.
- It cannot say whether the market price follows NAV or the listed call more closely. The answer changes with the width
  of the quotes.
- It cannot show the size that a holder can trade at these quotes. The listed prices are quotes with a 15-minute delay,
  not fills.
- The study printed about 800 numbers. Five were named in advance as headlines: the median gap, the gap change on
  large days, the premium change, the error table and the bridge. All others are secondary.
