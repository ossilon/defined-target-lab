# Changelog

## Unreleased

- `docs/CLOSURE.md`: the closure watch had its first run on real filings. It read the filing list of the trust. SEC
  refused the one document that it asked for (HTTP 403). The page now tells you to open each link in a browser.

## v0.3.1 (2026-12-25): the volatility release

The release adds a volatility model, two guards and a study of the first sell-off. An independent audit found errors
in the code and in the text of five findings, and this release corrects them. No frozen rule, band or verdict changed,
and no recorded forecast changed.

### Corrected: findings F12 and F23 to F26 (2026-12-25)
- F12: the 3-year volatility at XX's strike rises by about 0.3 points for each 10% fall, not by about 1 point. The
  first version paired the price of an earlier trade with the closing index. This error pushed the slide up. The
  default slide of the simulator (+1.0) stays, as an assumption for a crash.
- F24: the error of the two-factor model grew during the test window. Its mean is 0 in the first quarter and -1.76
  points in the last. Standard errors that allow for serial correlation are larger, and the pass over the constant is
  well within the noise. The registered verdict stays PASS.
- F24: the smile needs about twice the vol of variance of the indices against 2009 to 2019 only.
- F25: M5 misses the registered accuracy target on precision at one checkpoint. The earlier version said that the
  model met the whole target. The text now also says that M6 does not price the indices that set its state.
- F25: P(beats SPY) now has a second value without the paths on which SPY loses about 99%.
- F26: M5 does not react too little to a fall. The earlier version compared two different spacings. The claim of more
  upside in rallies is gone, because most of it came from a lower NAV at the start.
- F17, F18, F22, F23 and `docs/MODELS.md` have the related notes. The pages in `docs/learn` for the simulator and for
  the Monte Carlo engine changed too.
- The simulator page calls its default slide an assumption for a crash. Before, it called the slide a measurement. The
  default value did not change.
- The numbers from the studies did not change. Two pins of `tests/test_golden_vol.py` follow the new text of F24.

### Added: a study of XX against the listed call (F27)
- `scripts/xx_vs_listed_study.py` and `definedtarget/tracking.py` compare XX with a twin made from the listed December
  2029 call, over 40 closes. FINDINGS F27 gives the result: in one sell-off, the mark of XX stayed near the listed
  call.
- The protocol is in the script, from before the first run. A second section holds the checks that came after a review.
- The study is exploratory. It changes no band, convention or verdict. The daily rows stay in the private data folder.
- The data cutoff of the study is now the end of the UTC day. A new run gives the same output fingerprint.
- Tests: `test_tracking`.

### Added: two guards in the daily routine, and a closure plan
- `forward/quotewatch.py`: a guard on the listed-option captures (the Dec-2029 calls and the three-expiry strike
  grid). It judges each session on the reading that the verdict script counts, and by the strikes that each open
  hypothesis needs. The message gives the cause, the last good close and the hypotheses. The causes are: symbols
  unknown to the service, zero quotes, a frozen feed, missing strikes, a late capture, an unreadable file or no
  capture.
- One bad session gives a note. The second in a row gives a STOP. While the outage lasts, the STOP comes back each
  Monday and the other days give a note. Both captures share one message. The guard is silent on a holiday and for an
  early close alone. It is also silent for a capture with fewer than five sessions, and after the last test date of a
  capture.
- `forward/closurewatch.py`: a watch on the SEC filings of the fund's trust. It reads the filing list each day and at
  most eight documents a day, the yearly prospectus updates last. A filing that names XX gives a STOP with its link. A
  new filing that announces the closure of other funds gives one STOP that says XX is not named.
- If the watch cannot read a new filing, a STOP on that day gives the link. While anything stays unread, the daily note
  says so, and at most once a week a STOP asks for a check by hand. The client keeps the project's generic name.
- `docs/CLOSURE.md`: what the lab does if XX closes, rolls or reverse-splits. It applies the frozen rules (P1 "Void
  events" and FC1 rule 8) and changes none. It names one open task: the forecast log cannot yet record a void month that
  has no forecast. Tests compare the page with the verdict script and with the forecast log.
- `forward/routine.py`: the order of the STOPs is now fixed. SEC news that may be about XX comes first, then the fund
  and its data, then the other guard messages. A guard that crashes gives a STOP and does not stop the daily log. The
  notes now also come back on a day without a priced close.
- Tests: `test_quotewatch.py` and `test_closurewatch.py` use fake answers and made-up captures.
  They check the thresholds on both sides. They also run 60 days in which SEC refuses 23 documents.
- Not tested: a download of a real SEC document, and the closure patterns on the raw text of a real closure notice.

### Fixed: the monthly forecast and the option captures
- FC2 rule 3: M5 and M6 now read only index files that the project saved by the deadline of the entry. A late run no
  longer uses or downloads a later file. If no such file holds the close, M5 and M6 are void and M1-M4 stay.
- If only a later file holds the VIX close, `scripts/forecast_check.py` stops and records nothing. The option
  `--late-vix` accepts that file for M4. The saved forecast then shows that the file came after the deadline.
- A late run now also examines the holdings, the NAV, the Treasury curve, the dividends and SPY. It compares the
  tables with the files that the project saved by the deadline. If a number differs, the command stops and records
  nothing. The option
  `--late-tables` accepts the numbers in the tables. The saved forecast then shows both values. FC1 rule 3 does not say
  which value counts.
- The daily capture now downloads the VIX, VIX3M and VIX6M on every run while a forecast entry is open. Before, a weekly
  copy could miss the deadline.
- FC2 rule 2: a failure of any kind in M5 or M6 makes that model void. It does not stop M1-M4.
- A blank or zero index close is now a missing close. M5 and M6 need all four closes.
- The public forecast log now shows a void FC2 model with the reason. The entry lists only the models that have a
  forecast.
- The command saves a forecast under its final name only when the file is complete. If a file is not complete, the
  command tells you what to do.
- `cloud_import` refuses an unusable reply and continues with the subsequent replies. An empty price for the S&P 500
  or SPY does not stop the import.
- If another program locks an option table, the next import adds the missing rows from the raw replies. It adds each row
  one time.
- `scripts/import_captures.py` shows how many option quotes it filed. It gives a warning if the newest close has no
  quote. Its exit code is 1 if it refused a reply.
- The two recorded forecasts stay the same, bit for bit. A new run on the same input files gives the same numbers for
  all six models.
- Tests: `test_fc2` calculates the four indices from the closed form at the tenors in the text of rule 4.
  `test_forecast` uses index files with known save times. `test_strips` and `test_listed` examine the bid and ask
  columns and zero bids. For each of 36 planted bugs, a test fails.

### Added: tests for the errors that the volatility tests did not see
- `tests/test_vol_errors.py` checks the standard errors, the correlations and the RMSE of the three smile fits. It
  uses direct derivatives and an independent pricer. It also compares the daily variance on a noisy day with a
  numerical search.
- `tests/test_vol_properties.py` checks random models with one factor and with two factors. Prices are finite. They rise
  with the forward and with each variance. They scale with the forward and the strike.
- `tests/test_vol_studies.py` reads the holdout dates from the text of the protocol and compares them with the code.
- `tests/test_vol_twofactor.py` measures the price table near the money at low variance.
- Each test failed when we put the related error into a copy of the code.

### Added: golden files for F23 to F27 and for the numbers of the audit
- `results/golden/` holds the aggregates of F23 to F27. `scripts/golden_vol.py` cuts them out of the saved output of
  each study. It refuses an output that no run manifest describes.
- `results/golden/audit_v031.json` holds the numbers that the audit added to F12 and F24 to F26. The same script cuts
  them out of the private audit report.
- `tests/test_golden_vol.py` compares the numbers in FINDINGS.md, README.md and `docs/MODELS.md` with these files. It
  also changes each golden number and checks that the comparison then fails.
- The publish scan accepts a golden file only if it has the known keys, short lists and no date in a key. It also
  refuses a run manifest that holds a clock time.

### Added: a check of the standard errors for days that are not independent
- `scripts/serial_errors.py` holds the estimator (Newey and West) that F12, F24 and F26 use. It makes series with a
  known truth and counts how often an interval holds it.
- The errors are too small for these samples. With the correlation of the daily errors in F24, an interval holds the
  truth 52% of the time, not 95%. F12, F24 and F26 now say so.
- Tests: `test_serial_errors`.

### Added: data versions by date for the study scripts
- The study scripts have a new option, `--data-as-of YYYY-MM-DD`. With it, a study reads the file versions that
  existed on that date.
- The run manifest of a study now names each data file that the study read, with its SHA-256.
- New runs of F18, F23, F24, F26 and the parameter script on the October data give the output fingerprints of the first
  runs. The short run of F25 gives the published rows.
- `scripts/xx_dynamics_study.py` has a short mode, `--skip-identities`.
- `scripts/m5_parameters.py` never changes an existing file of frozen parameters.

### Added: `tests/run_tests.py --jobs N`
- The option runs the test files in N processes at the same time. The run still ends with one failure count and the
  correct exit code. A process that stops early counts as a failure.
- The default run now stops with an error if no test file matches the name. A test file that calls `sys.exit` counts as
  a failure. Before, both cases could end with no failure.
- Tests: `test_run_tests`.

### Changed: code fingerprints do not depend on line endings
- New run manifests fingerprint source files with LF line endings. A Windows copy with CRLF line endings gives the same
  fingerprints. The old manifests hold LF fingerprints, so they stay comparable.
- New entries of the forecast log use the same rule. `.gitattributes` now keeps LF line endings in Python files and
  keeps the forecast log as it is.

### Fixed: the stated accuracy of the two-factor price table
- The text of `pricetable.build_two` gave one accuracy for all states. Near the money at low variance the error is
  larger. It is 3.2e-4 of the forward at 10 days, 2.9e-4 at 31 days and 1.4e-6 at 1 year. Farther than 0.05 from the
  money it is at most 6.7e-6.
- The tables did not change, so no recorded forecast moves.

### Audited: the tests
- The independent audit put 28 errors into copies of the code. The tests of that time found 17 of them. The new tests
  above cover the gaps that the other 11 showed.

### Known limits
- The captures of the listed options have no quotes for the closes from 2026-12-22 to 2026-12-24. The open hypotheses
  H13, H17, H19, H20 and H21 need these quotes.
- The checks of the audit in F12 and F23 to F26 use private data, and the repository does not hold their scripts. It
  holds the estimator of the errors and the numbers.
- Some numbers have no golden file. Examples are the numbers that the audit added to F23, the ranges of eta by period
  in F24 and the two identities of F25. That run of F25 takes about four hours. `tests/test_golden_vol.py` lists them
  all.
- The first run manifests of the volatility studies named no input files. The new ones do.
- The version number changed after the runs of 2026-12-25, except the runs of F27 and `serial_errors.py`. So the
  manifests of the other runs name a different `definedtarget/__init__.py`. The manifests of F25 and F26 also name an
  earlier `forecast.py`, and that of F26 an earlier `fc2.py`. These later changes do not touch the calculations of the
  studies.

### Frozen (2026-10-23): protocol FC2
- FC2 adds two models, M5 and M6, to the monthly forecast check from its first origin (2026-10-30). Both use the
  two-factor model. M5 has the parameters that passed the holdout test (F24). M6 has the same fit on all data
  before the freeze. Neither replaces the other because of the results. The ledger holds the parameters.
- From FC2 on, a new ledger entry records its UTC date, not its time. Code that needs an instant reads the date as
  the end of that UTC day.

### Frozen (2026-10-21)
- H20: the 3-year skew-stickiness ratio of the listed S&P 500 options lies between 0.5 and 1.5 (sticky strike).
- H21: between one and three years, the ATM skew decays with an exponent between 0.4 and 1.1.
  Both are tested on closes from 2026-11-02 to 2027-04-14 and reviewed on 2027-04-15.

### Added: data (step 1)
- Cboe VIX9D, VXN, SKEW and VVIX daily histories join the weekly capture.
- `forward/strips.py`: a daily capture of one strike grid (6,500 to 10,000) at three expiries (Dec-2027, Dec-2028,
  Dec-2029) for H20 and H21, with the feed's reported delay stored per reading; `cloud_import.import_strips` and
  `scripts/import_captures.py` file the cloud replies.
- `cloud_import`: a reply file whose name is not a read time is now refused on its own instead of stopping the import.

### Added: the volatility package, closed-form judges first (step 2)
- `definedtarget/volmodel/` (imports only the standard library, numpy, numba and scipy):
  - `heston`: the Heston model, its characteristic function in the continuous form, and its moments;
  - `pricers`: two independent European pricers, COS and the Lewis-Lipton integral, plus a checked price that
    requires them to agree; the COS range comes from Chernoff's bound, not the paper's 12 standard deviations;
  - `varswap`: the log-strip of option prices and the Heston VIX identity VIX^2 = a + b v0;
  - `black`: a copy of Black-76 and its implied vol, kept bit-identical to `definedtarget.pricing`;
  - `calibrate`: a Levenberg-Marquardt Heston fit with standard errors and the correlation of the estimates.
- Tests: `test_vol_heston`, `test_vol_pricers`, `test_vol_varswap`, `test_vol_black` and `test_vol_calibrate`.
- `scripts/vol_identification.py` and FINDINGS F20: what this project's quote layout can identify.
- FINDINGS F21: two corrections to the COS method's standard reference for long-dated Heston options.
- `docs/MODELS.md`: the mathematics and sources, starting with the volatility model.

### Added: Heston paths and price tables (step 3)
- `volmodel.stochvol` simulates the index and its variance with the QE scheme of Andersen (2008). The martingale
  correction is on by default. The full-truncation Euler scheme is there for comparison only.
- The simulation uses the random streams of the Monte Carlo engine. With eta = 0 and v0 = theta it gives the same
  numbers as `montecarlo.paths.lognormal`, bit for bit.
- `volmodel.pricetable` holds Heston implied vols on a grid and prices calls by Black-76 at the interpolated vol.
  `pricers.cos_call_surface` prices the grid in one calculation.
- Tests: `test_vol_stochvol` and `test_vol_pricetable`. The tests reproduce 13 published biases of Andersen. They
  also check exact moments, prices at fine steps and the martingale identity of the marked option.
- `scripts/qe_bias_study.py` and FINDINGS F22: the bias of each scheme at the strike of XX, and the martingale
  identity at the accuracy target of v0.3.1.
- `docs/MODELS.md` is now in Simplified Technical English (ASD-STE100). `scripts/ste_check.py` checks it.
  `tests/test_docs_models.py` checks that each file and function that the document names exists.

### Added: the fit to real data under the holdout (step 4)
- `volmodel.termstructure` fits the Heston term structure to vol indices, with a block bootstrap for the band.
- `calibrate.fit_heston_days` fits the smile to trades on many days, each day with its own variance.
- `definedtarget/listedvols.py` gives the implied vols of the listed December 2029 calls from their daily trades.
- `scripts/vol_holdout_study.py` holds the protocol. Its commit came before any test-window number. FINDINGS F23
  gives the result: the model misses the accuracy target, and its dynamics explain the weekly moves best.
- After a code review, the study prints the end date of each index file. It also counts the converged bootstrap
  refits and the weekly pairs that span a gap. Trade dates now refuse a bar stamp outside the evening.

### Added: the two-factor model (step 5)
- `heston.DoubleHeston`: two independent Heston variance factors. Both pricers take it: its characteristic function
  is the product of the factors' functions.
- `termstructure.fit_two` fits the two-factor term structure with both daily variances at 0 or above. The slow
  factor carries its drift, so the fit stays finite when the slow speed goes to its floor.
  `termstructure.vol_of_variance` measures each factor's eta from the time series of the indices.
- `calibrate.fit_double_days` fits the smile on many days. `stochvol.simulate_two` simulates the two factors with
  one QE step and one martingale correction each.
- `stochvol` now uses one QE step function for one and two factors. The one-factor outputs stay the same, bit for bit.
- `tests/test_vol_twofactor.py` holds the judges.
- `scripts/vol_twofactor_study.py` holds the protocol. Its commit came before any two-factor number from a test
  window. The one-factor results of F23 on the same test days were already known. FINDINGS F24 gives the result: the
  model passes the accuracy target, and its slow factor does not revert.
- After a code review, a boundary fit's own parameters are a valid start, and `vol_of_variance` gives NaN for a
  factor with nothing to measure. `simulate_two_model` refuses a model that is not a `DoubleHeston`. The study also
  prints a check added after the run: the paired difference against the constant, with weekly-block errors.

### Added: XX along two-factor paths and its studies (step 6, part 2)
- `definedtarget/xxdynamics.py` moves the index and both variances together and marks XX at each session at the
  price of the model itself. `pricetable.build_stack` and `pricetable.table_at` give the tables at each remaining
  maturity.
- `scripts/xx_dynamics_study.py` and FINDINGS F25: the life of a buyer under the dynamics model, next to the constant
  vol and the slide rule. It also gives the two identities of the accuracy target for the dynamics model.
- `scripts/marking_d_study.py` and FINDINGS F26: the lives of F18 on real paths, also marked by the dynamics model.
- Tests: `test_xxdynamics`.

### Added: two-factor price tables and the draft forecast model M5 (step 6, part 1)
- `pricetable.build_two` and `pricetable.calls_two`: price tables for the two-factor model, with the implied
  variance on a grid of log-moneyness and the two vols. `pricers.cos_call_surface_two` prices the grid.
- `definedtarget/forward/fc2.py`: the draft model M5 for the monthly forecast check (protocol FC2, not frozen yet).
  `forward.forecast` adds the FC2 models to the record of an origin from the freeze date of FC2. It does not change
  M1-M4. The command `scripts/forecast_check.py` takes `--fc2-draft` in dry runs.
- `scripts/m5_parameters.py` fits the two candidate parameter sets for M5. It writes them to the private data folder,
  because the fit uses licensed trade data. The ledger entry of FC2 will hold the chosen numbers.
- Tests: `test_fc2`, and new checks in `test_vol_twofactor` (the tables and their martingale identity).

### Fixed: a code review of steps 2 and 3 (2026-10-23)
- The price table priced states outside its grid too low. It returned 0 above the strike range and capped the vol
  at 120%. The grid now covers k from -3 to 3 and vols up to 200%, and the COS pricer prices each state outside it.
- The strike-grid capture refused a whole reply when one row reported a different feed delay. Each row now keeps
  its own delay.
- The variance of the log price lost digits for a small speed of mean reversion, down to a negative value at
  kappa = 1e-6. For kappa below 0.01, or kappa T below 0.001, the code now uses a numerical derivative.
- Smaller fixes: the fitter accepts zero iterations, and the style lint prints paths outside the repository. The
  lognormal limit skips unused random numbers, and the table needs no scratch arrays.

## v0.3.0.1 (2026-10-18)

Fixes from an independent external audit of v0.3.0. The audit ran the full test suite on Linux (Python 3.10 and 3.12)
and reproduced F17 and F19 byte for byte there; it supplied a reproduction for every finding, and each fix below was
checked against that reproduction. No frozen claim, band, window or rule changed; the monthly forecast check (FC1)
has no entries yet, so every FC1 fix applies from its first month.

### Fixed: the monthly forecast check (FC1), before its first origin (2026-10-30)
- A blank or invalid NAV or SPY close is refused instead of being scored as NaN and recorded for good; the log never
  writes a NaN (`allow_nan=False`), and a PIT outside (0, 1) is refused.
- Void months (rule 8) are enforced. `outcome` checks the data for a roll or option change, a reverse split,
  options per share moving more than 5% between closes, and every event in `data/external/void_events.csv`, and
  refuses to score a month with one; otherwise it scores only after the operator confirms the review of the issuer's
  notices (`--no-events`) or records the void (`--void "..."`). The outcome entry records how the review was done.
  Before, a reverse split was treated as an ordinary creation and scored.
- Deadlines end with the deadline session's close, 16:00 New York (13:00 on an early-close day; one FC1 deadline is
  one: 2029-07-03), as rule 7 says "by the end of the second NYSE session"; the code used the end of the day. No entry
  can be recorded before its own session has ended.
- A forecast saved privately whose log entry failed to write is logged from its saved bytes on the next run (never
  recomputed); the log is checked before any work.
- Rule 9's report is part of the workflow: `due` lists it after every 12 outcome entries and after the last, and
  `report` appends the summary (PITs only) to the log.
- The saved forecast records which saved files its inputs came from (the issuer's holdings file and the VIX history:
  name, download date, SHA-256), and the VIX history is the one captured by the deadline when one exists, so a
  later revision of either is visible. Forecast entries fingerprint every loaded module, the input code included.
- The inputs are checked (finite, positive where they must be) before a forecast is saved.
- From the independent re-check of these fixes: a PIT is checked before rounding, so a crash month whose SPY PIT
  rounds to 0.0000 (a valid rule 6 value) is recorded, not refused; an options-per-share move that reverts on the
  next close (a duplicated option line) is noted, not treated as a void, while one that stays is a void; a roll
  first seen on the target close is found (the check reads one close past each end); `due` and the daily routine
  mark lateness at the session's end and print the right closing time (13:00 on 2029-07-03); the saved forecast
  carries the fingerprints of the code that computed it, so a recovered entry names that code; a logged forecast
  whose private file is lost is never recomputed (back up `data/forecasts/`).
- From a confirmation of those fixes: a file glitch counts only when confirmed (one close off, then back for two
  closes in a row), so a real split on T-1 or T followed by one bad file stays a void; a roll seen only on the
  last close available is an unconfirmed event, not silence; a confirmed glitch on the origin day no longer
  voids the month; and `outcome` prints the data's notes before asking the operator to confirm.

### Fixed: a published table
- FINDINGS F18: each synthetic XX held half of XX's cash weight (0.45% instead of 0.94% at the start; the cash was
  scaled for 0.48 calls while the script prices one). Corrected and rerun: drawdowns moved 0.3-0.4 points (median
  83.7% with real VIX1Y against 91.2-91.3%), peaks 0.01-0.03x, and the share of real-VIX1Y lives that touched 2x
  from 70.7% to 70.2%; the gaps between markings and the measured slide (3.55 points per -10%) did not change.

### Fixed: install, engine and scanner
- `pip install .` failed: `keywords` and `classifiers` sat under `[project.optional-dependencies]` (since v0.2.3).
- Exact percentiles keep each distinct value once, so a payoff of exactly zero on most paths costs one entry instead
  of one per path; the docs no longer say "fixed memory" (the replay keeps one histogram bin's values).
- `run_to_precision`'s pilot obeys `max_paths` and the chunk size, and a target standard error of 0 is refused; the
  docs say the standard error is an estimate that a rare, unseen payoff can make too small.
- The engine refuses a bootstrap history with no columns (the kernel read past the array), and the XX layer refuses
  non-finite or invalid pricing inputs.
- A session at its previous high no longer counts as underwater (XX layer and F18); no published number moved.
- Wilson intervals reach exactly 0 and 1 at 0 and n hits.
- Run manifests reduce a Windows path to its file name on any system; the GPU stress test records its input file;
  the F18 script's VIX1Y fetch date moved from its printed output into the manifest's settings.
- The look-ahead checker's docs no longer say it "proves" causality: a clean result means none was found at the cuts
  and futures it tried.
- Tests: a cross-platform test compared two `exp` implementations bit for bit and failed on Linux (now within 1e-15);
  the import-isolation test also catches relative imports that leave the engine; the scanner accepts only the shapes
  the tools write in the forecast log and the manifests folder.
- Left for the v0.3.3 interface review: checks on the single-number random-number functions, and the barrier-at-start
  and step-numbering conventions.

## v0.3.0 (2026-10-18)

A Monte Carlo engine for the CPU and an optional NVIDIA GPU (`definedtarget.montecarlo`), with XX as its first user:
XX repriced along every simulated path, four studies of what a holder lives through (FINDINGS F14-F19), a
look-ahead checker, run manifests that make every published number reproducible, and a monthly forecast check of
the engine against XX's real NAV (protocol FC1, frozen before its first month). An independent audit reviewed the
release; its findings and a second check of the fixes are listed below. The `definedtarget.montecarlo` interface is
provisional until v0.3.3: names and arguments may change.

### Added: the engine (`definedtarget.montecarlo`)
- **Random numbers** (`montecarlo.rng`): a Monte Carlo engine that imports nothing else from the package, so other
  projects can use it unchanged. Counter-based random numbers (Philox4x32-10) addressed by (seed, path, draw, stream),
  52-bit uniforms that are never 0 or 1, and Wichura's AS241 inverse normal. Results do not depend on the number of
  threads, the chunk size or the device: the optional GPU twin (`montecarlo.gpu`, needs CuPy) returns the same 32-bit
  words and uniforms bit for bit, and the same normals except about 1 in 40,000 tail draws, whose last digit can
  differ because NVIDIA's log rounds differently (405 of 16.28 million on the test machine). Tests against
  Random123's published known answers (7 and 10 rounds), scipy's `ndtri` (to 1e-14 relative from p = 1e-300), thread
  and chunk invariance, and loose statistical checks. `scripts/b17a_gpu_first_test.py` and FINDINGS F14: a first GPU
  speed test.
- **Honest error bars** (`montecarlo.stats`): mergeable moments (chunks, threads and devices combine exactly), Wilson
  intervals for probabilities, distribution-free percentile intervals. A coverage test runs 1,000 independent runs
  against exact lognormal answers: the 95% intervals contained the truth 94.0% (price), 94.2% (P(S_T > K)) and
  95.4-95.8% (percentiles) of the time, inside the 93.2-96.8% band fixed in advance. For a rare event with about 2
  hits per run, the textbook (Wald) interval covered only 87.7%; Wilson's covered 94.8%.
- **Lognormal paths** (`montecarlo.paths`) on any time grid, including the real trading calendar
  (`times_from_dates`). Each path reports, in one causal pass: the end level, the highest close, the drawdown at the
  end, the maximum drawdown, the first close at a barrier, the exact chance that the continuous path touched the
  barrier between closes (Brownian bridge), and levels at checkpoints. Exact formulas judge it, all within 3 SE: the
  end distribution on 814 unequal calendar steps, the martingale property at 11 checkpoints, Spitzer's identity for
  the expected highest close and (by time reversal) the drawdown at the end, and the reflection principle for a
  continuous touch (+28% before expiry: exact 0.54079). Two approximations sit within allowances fixed in advance:
  Broadie-Glasserman-Kou for touches checked at closes, and Magdon-Ismail's zero-drift expected maximum drawdown
  (extrapolated 0.25090 against 0.25066).
- **Fixed-memory results** (`montecarlo.stream`): results from any number of paths, chunk by chunk. Percentiles come
  from a 65,536-bin histogram plus one replay of the same paths (the random numbers are addressed, so a replay repeats
  them exactly); the replay keeps only the values in the needed bin and returns the same order statistics as a full
  sort, bit for bit (tested on 3 million values; it kept 7 to 1,248 of them). `run_to_precision` runs until a target
  standard error is met or a path limit is reached, and reports which. On the test machine's CPU
  (`scripts/billion_paths_demo.py`, seed 777): the option value to SE 0.004 took 1.10 billion paths in 27 s (54.67960,
  SE 0.00383, against Black-76 54.67744), and the exact median of 1 billion end prices took 52 s while keeping
  191,183 values (843.67031 against the exact 843.66528).
- **History bootstrap** (`montecarlo.bootstrap`): the circular stationary bootstrap (Politis and Romano, 1994) builds
  paths from blocks of real history with random lengths of a chosen mean; several columns travel together;
  `equal_moments` gives history any chosen mean and spread, so a bootstrap and a lognormal with the same inputs
  differ only in shape. Tests on synthetic history with fat tails and strong serial correlation check: every row
  equally likely at every step, geometric block starts, the exact mean, and the exact variance of a path's sum (errors
  of 1.09, -0.92 and -0.12 standard errors for mean blocks 1, 5 and 40).
- **GPU path kernels** (`montecarlo.gpu.lognormal`, `.bootstrap`): the same inputs, measures and operations as the CPU
  kernels; the bootstrap matches the CPU bit for bit, the lognormal to about 1e-16. On the test machine they run 2.4x
  and 16x faster than 24 CPU threads. `scripts/gpu_stress_test.py` runs them at full load for a set time with
  temperature logging, a temperature stop and CPU spot checks (FINDINGS F16: 5 minutes, 0.75 trillion path-steps,
  66 C peak, 0 mismatches).

### Added: XX along every path, and what it shows
- **XX along every path** (`definedtarget/xxpaths.py`, the XX layer on top of the engine): the fund repriced each
  session with the simulator's model (Black-76, fee, cash, the slide rule), with NAV drawdowns, time underwater,
  first touches of 2x / 5x / 10x and XX against SPY. Tests judge it against sim.share_value, the payoff, a
  plain-Python recomputation of whole paths, and the martingale identity. `scripts/xx_paths_study.py` and FINDINGS
  F17: at the risk-neutral drift XX touches 2x in 49% of futures but ends above its start in 23%; the slide rule
  pulls the expected mid-life mark about 5% below today's price, an open question for the vol model.
- **History study** (`scripts/bootstrap_study.py`; FINDINGS F15) on the S&P 500 since 1950 and the US market since
  1926: generators built from 1950-1999 understated 2000-2026's drawdowns (37-39% of windows above their 90th
  percentile; that era ran at 19.2% volatility against 13.6%), and at the same daily volatility, post-1950 S&P
  history makes XX's option worth 13-24% less than the lognormal model, mostly through a thinner 3-year upper tail.
- **Slide-rule test on real history** (`scripts/slide_rule_test.py`, FINDINGS F18): 198 synthetic XXs on real S&P
  paths since 2007, marked with constant vol, the slide rule and real VIX1Y. VIX1Y moves 3.5 times as much as the
  rule; the vol assumption moves XX's drawdowns and peaks by several points, so path statistics carry a model-risk
  band.
- **Effective leverage** (`xxpaths.effective_leverage`): the fund's realized move per 1% ETF move on up days and on
  down days, against its elasticity at the previous close. `scripts/effective_leverage_study.py` and FINDINGS F19:
  with vol moving against the index, XX, the call inside it and the listed S&P 10,000 call lose the same leverage on
  both sides and show the same mid-life value gap, so the effect is the option's, not the fund's.

### Added: no look-ahead, reproducible results, a forecast check
- **No look-ahead** (`montecarlo.causal`, tests/test_lookahead.py): `causal.check(rule, series)` replaces the future
  after each cut point with eight different futures (reversed, shuffled, flat, a crash, a spike, noise, none at all, a
  longer one) and requires every earlier output to stay identical, bit for bit; series up to 1,000 rows are cut at
  every row. It passes causal rules and catches a centered average, tomorrow's value, a full-sample z-score, a
  one-row peek at the end, a peek on month-ends only (at exactly those 28 cuts), a rule that peeks only when a crash
  is coming, and a rule that reads the series length. It proves that a rule does not read the future; it does not
  check execution timing (a decision at a close may only earn later returns), parameters fitted on the whole
  history, or data revised or published late. Every path engine (lognormal and bootstrap, CPU and GPU, and the XX
  layer) reports at session k exactly what a run stopped at k reports, bit for bit; the bootstrap's row choices up to
  step k do not depend on the path's length; and FC1's inputs for an origin ignore every later row. Later strategy
  rules (v0.3.2) must pass the same checker.
- **Run manifests** (`montecarlo.manifest`, standard library only): every study script (bootstrap, XX paths, slide
  rule, effective leverage, the billion-path demo and the two GPU speed tests) writes
  `results/manifests/<study>_<date>_<output>.json` with its arguments, seeds, settings, the SHA-256 and size of each
  input file, the SHA-256 of every code file the run loaded, the library versions and the SHA-256 of everything it
  printed. A seeded study run again on the same inputs and code must print the same output (`manifest.same_output`);
  the four seeded studies reproduce FINDINGS F15, F17, F18 and F19, and the repository publishes their manifests.
  File names only, the date only, no folders or machine names.
- **The monthly forecast check** (protocol FC1, frozen 2026-10-17 UTC before its first origin, 2026-10-30): at each
  month's last close the engine forecasts XX's growth to the next month's last close under four models (M1 the
  simulator's slide rule, M2 no slide, M3 the slide measured on VIX1Y paths, M4 VIX as the month's path vol), saves
  the forecast privately and logs its SHA-256 in `forward/forecast_log.jsonl`; a month later it logs each model's
  PIT for XX and for SPY. Log only, no verdict; 39 months to expiry. `definedtarget/forward/forecast.py`,
  `scripts/forecast_check.py`; the daily routine notes a due entry and stops on a late one. Tests judge every model
  against an exact answer (XX's NAV at the target depends only on SPY's level there): worst gap 0.0019 at 200,000
  paths.
- The identifier scan now catches a Windows home path written with doubled backslashes (as JSON writes it), accepts
  the forecast log and run manifests (it still scans their contents), and accepts "analyses" (the American plural of
  "analysis"). `slide_rule_test.py` prints the VIX1Y file's fetch date, not its time.
- Docs: docs/learn/06-the-monte-carlo-engine.md; the README's tools, speed and install sections; FC1 under "Check
  the freeze".

### Changed after the independent pre-release audit
The audit found no defect in the engine's results, the XX layer or the forecast check's code, and reproduced every
published table value in FINDINGS F15, F17, F18 and F19; a second independent check confirmed the fixes. Fixed from
their findings:
- The README's speed line credited the SPY-path kernels' times to "XX paths"; the XX layer, which reprices the fund
  every session, runs on the CPU only, at about 10 s per million paths.
- Run manifests fingerprint only the code a run loaded (plus the script), so a new, unrelated file no longer makes a
  published manifest fail `same_output`; the published manifests were regenerated at this release.
- Recorded sources for quoted numbers: `xx_paths_study.py` prints F17's martingale gaps (updated to its
  1-million-path output), `bootstrap_study.py` prints F15's two volatilities, and `scripts/billion_paths_demo.py`
  (seed 777) produces the billion-path figures (updated). F15's headline now names post-1950 S&P history (history
  since 1926 gives +6% to -14%); F17's touch change reads 2.7-3.8 points.
- The engine refuses NaN or infinite vol, drift and times, a NaN, infinite, zero or negative barrier, a constant
  history in `equal_moments`, and fractional seeds, path counts or checkpoints, instead of returning NaN, a silent
  wrong answer or a truncated number.
- `causal.check` also tries a future with no rows and a longer one, so a rule that reads the series length is
  caught; rules must therefore accept any length from 1 row up, and a rule that refuses a short series gets an error
  that says so.
- The forecast check: a PIT exactly at the first or last saved point interpolates, as FC1 rule 6 says (it returned
  0.0005 / 0.9995); the saved forecast also records the library versions and the SPY close's source; its test judges
  the forecasts with an independent scipy formula.
- Public code no longer cites private planning files.

## v0.2.3 (2026-10-17)

Fixes from an independent external audit of v0.2.2, checked by a second independent audit before release. The
external audit reproduced each defect with synthetic data; its probes now run as regression tests, except one
documented reading (price sources) and one design point left for a later release (each test loads every input). No
frozen claim, band, window or minimum sample changed.

### Fixed
- **H1 and H9** count only creation events before 2027-10-14 and never review after that date (P2: they never
  extend). A void event before the deadline now gives "void" instead of "inconclusive".
- **H5** reads "no data" when the dividend file has no December 2026 ex-date. It no longer moves on to a later
  ex-date; only fewer than 3 qualifying calls moves the test.
- **H7** reads one fixed cutoff, the end of its review date (2030-01-10, UTC), so its result cannot change with the
  run date. Open point: the issuer publishes its reference close the next day, so as P2 stands only an official
  close added by the end of 2030-01-10 can decide H7, while H7's test names the issuer's close. A clarification is
  planned for protocol P3.
- **H19** applies the listed-quote rule to its call-spread legs: a quote whose implied vol does not solve (for example
  a price above the no-arbitrage bound, or a zero bid) counts as missing, and so does a spread probability outside
  0-1. It moves to other strikes only when 9,600 or 10,400 is no longer quoted at all.
- **Hand-maintained inputs** (`closes.csv`, `tv_closes.csv`, `spy_dividends.csv`, `void_events.csv`) are saved as
  dated copies on each capture run, and a review reads the copy that existed by its cutoff. A later edit no longer
  changes an earlier review. H5's December dividend must therefore be imported by 2026-12-21 23:59:59 UTC; from
  2026-12-01 the status line says so.
- **Recording** waits while the data behind a fund-data verdict hold an unexplained accounting-identity failure, or
  while a void event dated before the review is known but was missing from the data captured by then (P1 voids by
  the event's date).
- **Regressions** with a regressor that never moves raise an error instead of returning a meaningless coefficient.
- **Captures** never overwrite raw bytes: copies saved in the same second each get their own file. The cloud
  import refuses a manifest path outside the data folder and keeps every earlier copy on a repeated name clash.
- **Simulator** (Python and browser): the value percentiles of a sold call now reach its falling tail beyond twice
  the strike. Example: a sold 100 call with 200 cash, S_T mean 180, vol 20%, one year: the 10th percentile is 72.02,
  not 100. New golden cases check this against an independent formula.
- **Packaging**: scipy is a declared dependency; openpyxl (reading saved Cboe FLEX reports) is the optional `flex`
  extra, and its tests skip without it.
- **Golden-file test**: compares numbers within each case's tolerance, so a fresh run on another platform passes.

### Documented
- H2: the frozen pass rule fails only an unexplained rise. A flow-day fall beyond rounding is judged by the
  total-fall band and is now reported for information (`flow_day_shortfalls`).
- Price sources: SPY and S&P 500 changes never use TradingView closes (P2 rule 7); the base-case implied vol may use
  one where the issuer file is missing (P1 rule 2).

## v0.2.2 (2026-10-17)

### Added
- **The verdict script** (`definedtarget/verdicts.py`, `scripts/verdicts.py`), promised by protocol P2 before the
  first review date (2026-12-21). It turns every frozen test and pass band into code: H1-H19 and H7a's checkpoints,
  P1's clean days, windows, minimum-sample extension (up to three months) and void events, P2's price, file-version
  and listed-quote rules. Before a review date it shows provisional numbers; on and after it, the verdict word. It
  appends a verdict to the ledger only when asked (`--record`), and refuses anything not final.
- **Data captured by the review date** (P2): `parse.captured_by()` makes every loader see only the files downloaded
  by a cutoff, so each review reads exactly what existed on its date.
- Tests on synthetic data with known answers: pass and fail for every band, pending, extension, inconclusive, void,
  the 15-event tests (H1, H9), H5's ex-date ratio, H7a's checkpoints, and which listed readings count under P2 and
  under a future P3.

### Changed
- VIX1Y (used by H4, H11, H18) is downloaded on every run instead of weekly.
- The listed-quote parser drops a zero bid as one-sided (it already dropped a zero ask).

### Fixed (independent audit B10c, before release)
- `--record` refuses an `--as-of` date after today, and records a verdict only after the day whose captured data
  decided it has ended (UTC). Each recorded verdict now names its data cutoff.
- H5 shows "no data" when an input is missing (dividend amount, reference close, holdings file). It never moves on
  to a later ex-date for that reason; only "fewer than 3 contracts" does.
- P2's price rule: TradingView closes (`tv_closes.csv`) no longer pass the source filter.
- H19 treats a one-day gap in the 9,600 or 10,400 quote as a missing close. It switches strikes only when a strike
  has lapsed.
- A zero bid, or a quote whose implied vol does not solve inside the solver's limits, counts as a missing close
  (H9, H13, H17); the stats report how many.
- Minimum-sample extension: a close on the last allowed day can complete the sample (verdict the next session), and
  a void event during the extension gives "void".
- H1 and H9 review only once the data captured by the review date hold 15 events. Fewer than 2 clean days, or a
  p-value that cannot be computed, gives "no data" instead of a crash or a verdict.
- H2 checks for rises on clean days only, as the frozen text says (the day after a creation may restore contracts).
- Void detection finds an exact 1-for-2 reverse split, ignores a one-day file glitch (a roll needs the new option
  line on two consecutive closes), and requires a source for every hand-listed event. Fund events no longer void
  H7a, which reads index closes only, as H7 does.
- P3 (when frozen) applies only to readings taken after its ledger entry. A crash in one review shows "error" for
  that hypothesis only.
- The conventions the frozen text leaves implicit are written in the module header.

## v0.2.1 (2026-10-17)

### Added
- **Link previews**: the simulator page carries preview tags, so a shared link shows a card (title, description
  and `docs/img/simulator-card.png`, drawn by `scripts/make_card.py` from the engine's own grid for the README example).
- **README** links to the live simulator. The identifier scan allows the simulator's own GitHub Pages address in the
  README and the page, and nowhere else (tests in `tests/test_license_guard.py`).
- Clearer page title for search results and shared links.

## v0.2.0 (2026-10-17)

The browser simulator: a no-install page that shows what one share of a defined-target call ETF is worth at any
index level on any date up to its target date.

### Added
- **Simulator model** (`definedtarget/sim.py`): value, leverage, one day's cost and odds for any fund made of option
  legs plus cash (calls or puts, bought or sold), with volatility that can follow the index. Pinned to
  `analytics.py` (odds, break-evens, values) and `pricing.implied_vol` for XX to 1e-9, and checked against a million
  simulated outcomes for puts, sold calls and strangles.
- **Browser engine** (`web/engine.js`, no libraries) and **self-test** (`web/selftest.html`): 780 answers written by
  the Python engine (`scripts/make_golden.py` -> `web/golden.js`, 101 KB) must all match in the browser; it opens
  from a double-clicked file too, and a test fails if the answers go stale.
- **The simulator page** (`web/index.html`, `web/app.js`): a date x S&P heatmap of one share's P/L, value or
  leverage, with the odds of finishing above each level; a summary (max loss, break-even, growth needed, leverage,
  one day's cost split into decay and carry); volatility shift and crash/crush presets; volatility that follows the
  S&P; the odds table with median-path growth. Inputs can arrive after a `#` in the link (never sent to a server).
  No libraries, no requests, no storage.
- **More of the simulator**: an ASCII graph mode; presets for a listed S&P 500 Dec-2029 10,000 call (per contract)
  and for any fund pasted as a short spec (calls or puts, bought or sold); the ETF and S&P fields fill each other;
  odds rows up to a 24% mean total return plus a custom row checked against history (FINDINGS F13,
  `scripts/history_windows.py`); a link at the end of the daily report opens the simulator with that close's inputs.
  Volatility is solved on the rising side of the value curve, so call spreads work. Scripts load with a version tag,
  so browsers never mix an old engine with a new page. A spec names its index (or the page infers it from SPY, QQQ,
  DIA, IWM and refuses a contradiction), can carry its own example prices, and comes with SPY call-spread, QQQ/NDX
  50,000 and DIA/DJIA 75,000 examples; for an index other than the S&P 500 the page relabels itself and greys out the
  S&P-only evidence (F10, F12, F13). An impossible price gets an
  explanation and a one-click fair price; SOLVE VOL and EXAMPLE confirm what they did.
- **docs/learn/05**: how to read the simulator.
- **Audit B10b** (independent model, full review of v0.2): its fixes are in this release: exact odds for funds with
  puts or sold calls, a link with a stray % no longer stops the page, index names containing "S&P" label correctly,
  hardened text escaping, comma checks on numbers, a pure-ASCII page, and broader self-test coverage.
- **Volatility slide measured** (FINDINGS F12, `scripts/measure_vol_slide.py`): the 3-year vol at XX's strike rises
  about 1 point per 10% S&P fall, a fifth of VIX1Y's 4.6.

## v0.1.1 (2026-10-17)

Fixes from audit B10a (an independent review of the pricing core, which it reproduced to 1e-7), plus new captures.

### Fixed
- **Theta across an SPY ex-dividend date.** The one-day step now takes a dividend going ex overnight off SPY's
  price. Before, the report for the eve of an ex-date would have shown a false gain (+1.24% of NAV for 2026-12-17,
  projected; corrected: -0.14%). The daily attribution gains a dividend line on ex-dates. (FINDINGS F8)
- **Odds rows relabeled.** "Expected total return" rows now read "mean total return", and two new columns show the
  median path's yearly growth (price only and total return). On 2026-10-13 the 10% row's median path grows 7.4% a
  year in price, below the 7.9% the strike needs. README, `docs/learn/02` and the calculator say so.

### Changed
- **Theta splits into time decay and carry**, with a second line for one day's cost if SPY rises along its forward
  price (2026-10-13: -0.13% of NAV = -0.07% decay - 0.06% carry; along the forward -0.05%).
- **Attribution in % of NAV, with a total row.** The "share of the move" column is gone: on flat days it divided
  by a number near zero.
- **Box-rate evidence flags** in the model table: `box_leg_decimals` and `box_flow_day`. (FINDINGS F9)

### Added
- **Listed-option capture** (`forward/listed.py`, `scripts/capture_listed.py`): files each TradingView reply for the
  listed S&P 500 Dec-2029 calls, checks protocol P2's read window across daylight saving and holidays, keeps
  out-of-window reads flagged, and treats one-sided quotes as missing for that strike.
- **Cboe FLEX execution reports** (`forward/cboe_flex.py`, `scripts/capture_flex.py`): downloads each trading day's
  report once and extracts the fund's own option trades, the raw material for measuring what creations cost.
- **Cloud capture import** (`forward/cloud_import.py`, `scripts/import_captures.py`): copies files from a private
  capture repository, refuses any file whose fingerprint no longer matches, and never overwrites a local copy. File
  versions now sort by download time.

## v0.1.0 (2026-10-16)

The first release covers one fund, Roundhill XX (S&P 500® Target 10,000 2030 ETF).

### Added
- **Pricing core** (`definedtarget`): Black-76 on an escrowed discrete-dividend forward, the US Treasury par curve
  bootstrapped to zero rates, Greeks per fund share, and an implied-volatility solver (Newton with a bisection
  bracket). numba prices 1 million options in 0.033 s on one CPU core. Audit A1 reproduced the core independently.
- **Fund spec** (`definedtarget/funds/xx.json`): every field carries a value, a status (VERIFIED, MEASURED,
  PROBABLE, ASSUMED or OPEN) and a source.
- **Daily tracker and forward test**: downloads the issuer's public files, keeps every version unchanged with a
  SHA-256 manifest, rebuilds NAV from the holdings to the cent, stops on any broken identity or stale input, and
  writes a one-page report (implied vol, leverage, Greeks, break-evens, odds, a daily move split into causes).
- **Calculator**: `py -m definedtarget calc` computes break-evens, a payoff table and odds without downloaded data.
- **Pre-registered predictions**: 20 testable claims about XX's behavior and their protocol, frozen on 2026-10-14
  in a hash-chained ledger (`forward/HYPOTHESES.md`). Only verdicts get appended.
- **Findings** F1-F11, including the odds that listed S&P 500 option prices imply (F10).
- **Explainers**: `docs/learn/` 01-04.
- **License guard**: a test fails if any publishable file holds a data file, an image, a daily series or a personal
  identifier; the scanner matches `.gitignore` the way git does.
- **Freeze proof**: an OpenTimestamps proof of the frozen ledger, `.gitattributes` that keeps its bytes, a test that
  pins them, and "Check the freeze" steps in the README. Protocol P2 clarifies verdict rules without changing any band.
- **Call-spread odds**: `analytics.call_spread_prob` and `prob_above_from_spreads`, tested on synthetic quotes.
- **Your own closes**: the tracker reads `data/external/closes.csv`, prices every close it can and lists the rest.
- **Citation**: `CITATION.cff` and a "How to cite" section in the README.
- Audit A2 (independent model) reviewed the release; FINDINGS S3 lists its fixes.
