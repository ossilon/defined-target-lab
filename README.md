# defined-target-lab

**Simulate, calculate and forward-test the Roundhill XX ETF (S&P 500® Target 10,000 2030) and other
defined-target call ETFs.**

**[Open the browser simulator](https://ossilon.github.io/defined-target-lab/web/)**: no install, and nothing you
type leaves your browser.

[![The simulator: one share's P/L on a date x S&P grid](docs/img/simulator-card.png)](https://ossilon.github.io/defined-target-lab/web/)

These tools price, forward-test and simulate defined-target call ETFs. The first fund is XX, which targets the
S&P 500 at 10,000 by 2030. No issuer sponsors this project. It gives no investment advice.

> This project provides general information only. Roundhill Investments and S&P Dow Jones Indices do not
> sponsor, endorse or affiliate with it. S&P Dow Jones Indices owns the "S&P 500" trademark. The fund names and
> tickers belong to their owners. Nothing here recommends a purchase or a sale. It ignores your objectives,
> finances and needs. Read the fund's prospectus before you invest.

## What is a defined-target call ETF?

A **defined-target call ETF** spends almost all its money on one batch of long-dated call options. The options
share one strike and one expiry. The strike sets a "target" level of an index: for XX, the S&P 500 at 10,000. The
expiry sets the "target date": January 10, 2030.

**At the target date** each share is worth about *(options per share) × max(ETF price − strike, 0)*, plus a small
cash balance. Below the target, the holder loses almost everything. Above it, gains grow point for point.

**Before the target date** the share acts as a leveraged bet. Its leverage changes every day. Volatility and
interest rates move its price.

**When the date arrives** the fund rolls into a new target and date.

### How it differs from its neighbors

| | Leverage | Can it go to ~zero? | Expiry |
|---|---|---|---|
| Daily-reset leveraged ETF (e.g., a 3x S&P fund) | Fixed (3x), resets daily | Rarely; it decays when markets chop | None |
| Buffer / defined-outcome ETF | Below 1x, upside capped | No | Yearly outcome periods |
| DIY LEAPS call | You choose | Yes | Yes |
| **Defined-target call ETF (XX)** | Changes daily (~5.6x in Oct 2026) | **Yes, below the target** | **Yes, then rolls** |

### A lottery ticket or a leveraged bet?

Investors may treat XX as a lottery ticket: a small sum that could return five or ten times its cost. Option
prices describe a different instrument. At the 2026-10-13 price, XX functions mainly as a leveraged bet that the
S&P 500 grows about 10% a year until January 2030, and the bet carries about a 61% risk-neutral chance of a
near-total loss.

| Outcome for a buyer at NAV on 2026-10-13 | Required S&P 500 price growth per year | Risk-neutral odds in listed option prices |
|---|---|---|
| Options expire worthless; about 1% cash remains | below 7.9% | about 61% |
| Recovers the purchase price | 9.8% or more | about 29% |
| Doubles | 11.6% or more | about 21% |
| Returns 5× | 16.6% or more | about 7% (3-11% across the bid/ask quotes) |
| Returns 10× | 24.1% or more | about 1% (extrapolated beyond the last listed strike) |

The 5× and 10× outcomes require the S&P 500 to compound at 17-24% a year for more than three years. Listed option
prices assign them odds of about 7% and 1%, but wide quotes leave these two rows uncertain: they do not differ
reliably from the simple model's 7.9% and 1.8%. Risk-neutral odds measure prices, not forecasts: if stocks
outperform cash, the real-world odds run higher. The figures come from one snapshot of delayed quotes (F10). A later
study measures how often the S&P 500 has delivered such growth.

## Status: December 2026

- **XX is a small fund.** Its assets were about $1.6 million in October 2026. Its issuer announced the closure of other
  small funds in November 2026 (example: the
  [SEC filing of 2026-11-27](https://www.sec.gov/Archives/edgar/data/1976517/000139834426020870/fp0101864-1_497.htm)),
  and those funds ended in December 2026. XX can close too. The page
  [If XX closes](docs/CLOSURE.md) says what the lab does then.
- **The first sell-off came.** From 2026-10-27 to 2026-12-15 the S&P 500 fell 10.7%. From 2026-10-30 to 2026-12-15, $1
  in XX at NAV became $0.52, and $1 in SPY became $0.91. By 2026-12-21, $1 from 2026-10-30 was $0.74 in XX. (F26, F27)
- **The forward test runs.** The ledger holds 20 frozen predictions of the first freeze and two more (H20, H21). It
  holds no verdict yet.
- **The monthly forecast check runs.** The [log](forward/forecast_log.jsonl) holds two forecasts and one outcome. The
  log marks the outcome and the second forecast as late. One month cannot rank the six models.
- **A data problem is open.** The captures of the listed options have no quotes for the closes from 2026-12-22 to
  2026-12-24. If the quotes do not come back, five hypotheses end inconclusive (H13, H17, H19, H20 and H21).
- **An independent audit checked v0.3.1.** It found errors in the text of five findings. FINDINGS.md says in each one
  what changed. No verdict changed.

### What the volatility release found

- **When the S&P 500 falls, the 3-year volatility at XX's strike hardly moves on average.** It rises by about 0.3
  points for each 10% fall. An earlier version said about 1 point. So do not expect volatility to cushion XX in a
  fall. (F12)
- **The volatility model passes its accuracy test, but its error grew.** The error is 1.25 volatility points over the
  test window. In the last quarter of that window a constant volatility was closer. (F24)
- **The model changes the odds of a buyer.** At the NAV of 2026-10-13, 28% of the model's paths end above the purchase
  price, against 23% under constant volatility. Fewer paths reach 5x or 10x. These are risk-neutral odds, not
  forecasts. (F25)
- **In the first sell-off, XX's mark stayed near the listed 3-year call.** The listed quotes were too wide to show
  more. (F27)

## XX ETF: headline facts

The code here computes each fact from the issuer's public daily files and public market data.
[FINDINGS.md](FINDINGS.md) records each method. The figures cover the first closes after launch (2026-09-30 to
2026-10-13). The daily report updates them.

- **Each XX share holds call options on 0.48 SPY shares** (strike $995.01, expiration 2030-01-10) plus about 1%
  cash. New money buys options in proportion, so fund flows do not change a buyer's exposure per share. (F1, F3)
- **The option's price implies a volatility of about 16.5-16.9%.** The pricing vendor's interest rate drives most
  of the uncertainty in that number: +0.5 points of rate ≈ −0.8 points of volatility. (F6, F9)
- **Leverage runs about 5.6×**: a 1% SPY move moves NAV about 5.6%. **Volatility counts as much**: one volatility
  point moves NAV about 10%, and one percentage point of interest rates moves it about 15%. (F6)
- **The finish line sits near S&P 9,995**, not exactly 10,000, because SPY's price does not equal S&P/10. The
  range spans about 9,955-10,040, depending on how much history the estimate uses. (F7)
- **A buyer at NAV on 2026-10-13 needs the S&P near 10,560 on the target date to recover the purchase price.** That
  takes about 9.8% price growth a year; reaching the strike alone takes 7.9%. The report's simple odds model uses
  one volatility for every outcome and puts the risk-neutral chance of finishing above the strike near 29%. Its
  "10% mean total return" row still leaves the options worthless 52% of the time: a mean is not the typical path,
  and that row's median path grows only 7.4% a year in price. The options become more likely than not to pay off
  only near a 12% mean total return (median price growth 9.4%). (daily report, F6)
- **The listed S&P 500 options price the odds differently.** On 2026-10-13, call spreads on the Dec-2029 calls put
  the risk-neutral chance of finishing above 10,000 near 39% (simple model: 29%) and the chance of breaking even
  near 29% (simple model: 23%). The volatility skew causes the gap: it moves probability toward modest wins. For
  5× and 10× outcomes the quotes leave too much uncertainty to separate the two models. One snapshot of delayed
  quotes. (F10)
- **On 2026-10-13, XX fell 2.3% while SPY held flat.** The day before was a creation day, when the fund's mark
  comes from its own purchase price; the mark fell back the next day (hypothesis H1 tests this pattern). The daily
  report books such a move as a fall in implied volatility (96% of it), because the attribution assigns any repricing
  of the option to volatility. (daily report)
- **Speed**: one CPU core of an Intel Core i7-13700K (16 cores, 24 threads) prices 1 million options in 0.033 s
  and solves 1 million implied volatilities in 0.34 s (median of 7 runs; single-threaded numba 0.68, Python 3.13).
  The Monte Carlo engine (v0.3) uses all 24 threads and, optionally, an NVIDIA GPU: 1 million S&P (SPY) paths over
  814 real sessions take about 1.4 s on the CPU and 0.6 s on an RTX 3080 (lognormal), 0.65 s and 0.04 s
  (bootstrap) (FINDINGS F16). The XX layer, which reprices the fund on every session of every path, runs on the CPU
  only: about 10 s per million paths.

## Tools

| Tool | Command (from the repository folder) |
|---|---|
| **Browser simulator** (v0.2): a date × S&P grid of one share's P/L, value or leverage, with the odds of finishing above each level, volatility scenarios, and presets for XX, a listed S&P 500 call or any fund you describe. No install; nothing you type leaves your browser. | [open it online](https://ossilon.github.io/defined-target-lab/web/), or open [web/index.html](web/index.html) from a copy ([how to read it](docs/learn/05-the-simulator.md)); [the self-test](https://ossilon.github.io/defined-target-lab/web/selftest.html) checks its maths against the Python engine |
| **"What must the S&P do?" calculator**: computes break-evens, a payoff table and odds across growth assumptions. Runs without downloaded data. | `py -m definedtarget calc --price 25 --spot 760 --iv 0.17 --rate 0.048 --as-of 2026-10-01` |
| **Daily tracker / forward test**: downloads the issuer's public files, checks the accounting, prices the option and writes a one-page report. A new copy prices each close from the first day it runs; to price earlier closes, add SPY's past closes ([data/README.md](data/README.md)) | `py -m definedtarget daily` then `py -m definedtarget report` |
| **Prospectus illustration**: recomputes the prospectus table | `py -m definedtarget prospectus` |
| **Pre-registered predictions**: a hash-chained ledger of testable claims about XX's behavior | [forward/HYPOTHESES.md](forward/HYPOTHESES.md) |
| **Verdicts**: computes each prediction's verdict from its frozen rule (provisional numbers before its review date); records a verdict only when asked | `py -I scripts/verdicts.py` |
| **Monte Carlo engine** (v0.3): seeded paths on the real trading calendar (lognormal or blocks of real S&P 500 history), on the CPU or an optional GPU, with error bars, exact-answer tests, no look-ahead and a run manifest for every study. It imports nothing XX-specific. Its interface stays provisional until v0.3.3: names and arguments may change. | `definedtarget.montecarlo` ([how it works and how to use it](docs/learn/06-the-monte-carlo-engine.md)) |
| **XX path studies** (v0.3): what a holder lives through path by path (drawdowns, time below the price paid, the odds of reaching 2x / 5x / 10x), the volatility rule on real paths since 2007, and history's shape against the bell curve | `py -I scripts/xx_paths_study.py`, `slide_rule_test.py`, `effective_leverage_study.py`, `bootstrap_study.py` (FINDINGS F15-F19) |
| **Monthly forecast check** (v0.3, protocol FC1; two more models from protocol FC2): the engine forecasts XX one month ahead under four models (six from 2026-10-30); a month later the log records where the real outcome landed | `py -I scripts/forecast_check.py due`, then `forecast`; a month later `outcome --no-events` after reviewing the issuer's notices (or `--void "..."`); `report` when `due` lists one |
| **Volatility model** (v0.3.1): a two-factor Heston model of the S&P 500 with two independent pricers. It fits the VIX family and listed options, and it marks XX along its own paths. | `definedtarget/volmodel/` and `definedtarget/xxdynamics.py` ([the mathematics](docs/MODELS.md)); `py -I scripts/vol_twofactor_study.py`, `xx_dynamics_study.py`, `marking_d_study.py` (FINDINGS F20-F26) |
| **XX against the listed call** (v0.3.1): how the fund and a listed 3-year call moved in the same sell-off. It needs your own captures of listed quotes. | `py -I scripts/xx_vs_listed_study.py` (FINDINGS F27) |
| **Guards in the daily routine** (v0.3.1): one watches the captures of listed options. The other watches the SEC filings of the fund's trust for news of a closure. | `py -I scripts/daily.py` ([what happens if XX closes](docs/CLOSURE.md)) |
| **Plain-English explainers** | [docs/learn/](docs/learn/01-what-is-a-call.md) |


## Install and run

Install Python 3.10+ with numpy, pandas, numba and scipy (scipy runs the verdicts' Welch tests; openpyxl is needed
only to read saved Cboe FLEX reports). The Monte Carlo engine's GPU path is optional: it needs CuPy and an NVIDIA
card, and everything runs without it.

```
pip install numpy pandas numba scipy
py -m definedtarget calc --price 25 --spot 760 --iv 0.17 --rate 0.048 --as-of 2026-10-01
py tests/run_tests.py
```

To run the test files side by side, add `--jobs 8` to the last command.

For the daily tracker, read [data/README.md](data/README.md). The scripts download the issuer's public files and
public market data into your own `data/` folder. Run every script that reads downloaded files with `py -I`
(isolated mode), e.g., `py -I scripts/daily.py`.

To install the package itself, run `pip install .` from the repository folder (`pip install .[flex]` adds
openpyxl). The `definedtarget calc` and
`prospectus` commands then work from any folder; `daily` and `report` read and write the repository's `data/` and
`forward/` folders, so run them from a copy of the repository. [CHANGELOG.md](CHANGELOG.md) lists each release;
[LICENSE](LICENSE) gives the MIT terms.

## Check the freeze

The predictions mean something only if they existed before the data that tests them. The first 21 lines of
`forward/predictions.jsonl` hold protocol P1 and the 20 hypotheses, frozen on 2026-10-14 (each entry records its
UTC time).
OpenTimestamps anchors the SHA-256 of those exact bytes, `bc2b73a352bb46ebebf184ee4fdbbb13a7576c22fbba259e897d9c96d0e8888b`,
in the Bitcoin blockchain. To check it:

1. Copy the first 21 lines, byte for byte, into a file named `predictions_2026-10-14.jsonl`:
   `py -c "d=open('forward/predictions.jsonl','rb').readlines()[:21]; open('predictions_2026-10-14.jsonl','wb').write(b''.join(d))"`
2. Verify that file against `forward/predictions_2026-10-14.jsonl.ots` with the OpenTimestamps client
   (`ots verify`) or on opentimestamps.org. The proof shows the date of the Bitcoin block.

Protocol P2 (clarifications that change no band) follows as line 22, appended on 2026-10-15; the ledger records the
append before the first capture of a test-period close. A second proof, `forward/predictions_2026-10-15.jsonl.ots`,
covers the first 22 lines (SHA-256 `a213dfabc265a43a3a88e8b5e96529dc402df60675fb8316d22b6127d45f339e`): repeat the
steps with `[:22]` and the name `predictions_2026-10-15.jsonl`. That proof was stamped later the same day, so it
shows that P2 existed by then, not that it came before the capture. Protocol FC1 (the monthly forecast check)
follows as line 23, appended on 2026-10-17 (UTC), before its first origin close, 2026-10-30; the repository's
public history dates it. Hypotheses H20 and H21 follow as lines 24 and 25 (2026-10-21). Protocol FC2 follows as
line 26 (2026-10-23, UTC). It adds two models, M5 and M6, to the monthly forecast check, also before the first
origin close. From FC2 on, the ledger records the UTC date of an entry, not its time. Verdicts append below and never
change earlier lines. The test
`tests/test_ledger.py` pins both sets of bytes, and `.gitattributes` stops git from changing their line endings.

## How the model works (short version)

- **Option value**: Black-76 (the Black-Scholes formula written with the forward price) prices the SPY option. It
  projects SPY's quarterly dividends as discrete payments and discounts with the US Treasury curve, bootstrapped
  from par yields. The report shows a financing spread over Treasuries as a sensitivity.
- **Implied volatility**: the solver backs it out of the issuer's daily option mark. The code scales the
  **Greeks** to one fund share.
- **Odds**: a lognormal model at the option's implied volatility computes them twice: under the market's own
  (risk-neutral) pricing and under several assumed future returns. The report shows them side by side. The model
  ignores the volatility skew; F10 compares it with the odds in listed S&P 500 option prices.
- **Checks**: the code rebuilds each day's NAV from the holdings. A broken identity, a stale input, a failed
  latest-day download or a changed fund document stops the run; a revised holdings file or a close without an SPY
  price adds a note. No failure passes silently.

[ASSUMPTIONS.md](ASSUMPTIONS.md) and [FUND_FACTS.md](FUND_FACTS.md) list every assumption and its status.

## What this cannot tell you

- Whether the S&P 500 closes above 10,000 on January 10, 2030.
- The prices the fund pays and receives in trades (the issuer publishes only its model marks).
- Whether the fund lives until 2030. A small fund can close at any time.
- What XX does in the next sell-off. The lab has seen one, and one sell-off is one observation.
- How likely a crash is. The volatility models put odds on a fall of 50% or more, but no option in their fits tests
  those odds.
- The price at which you can trade. The listed prices here come from quotes with a delay, and the quotes are wide.
- The roll rule for the next target period (unpublished).
- Your tax position.

## Data, licenses and attribution

- This repository contains no licensed data. It holds statistics of the studies only. The scripts download each user's
  own copy of the data.
- Fund files: Roundhill Investments' public website (informational use; republishing requires their permission).
- Volatility indices: Cboe. Interest rates: US Treasury (public domain). SPY dividends and past closes: files each
  user adds from a source they may use (data/README.md). F10's listed-option quotes: the author's TradingView
  account (display-only license; the repository holds only derived figures).
- Code: MIT license, provided "as is", without warranty.

## Feedback

Open an issue to report a bug, question a number or suggest a feature. Corrections to the findings matter most:
each one comes with its method, so anyone can check it.

## How to cite

If you use these tools or findings, please cite:

> ossilon (2026). *defined-target-lab: open tools to price, forward-test and simulate defined-target call ETFs*,
> version 0.3.1. https://github.com/ossilon/defined-target-lab

GitHub's "Cite this repository" button gives the same reference in other formats ([CITATION.cff](CITATION.cff)).
