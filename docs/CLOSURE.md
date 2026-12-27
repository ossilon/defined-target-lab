# If XX closes, rolls or reverse-splits

XX is a small fund. Its issuer announced the closure of other small funds on 2026-11-27, and those funds ended in
December 2026. One example is the [SEC filing of 2026-11-27](https://www.sec.gov/Archives/edgar/data/1976517/000139834426020870/fp0101864-1_497.htm)
for the Roundhill Box Spread ETF.

This page says what the lab does if XX closes. It applies frozen rules and adds none. The rules are in
[forward/HYPOTHESES.md](../forward/HYPOTHESES.md): the "Void events" rule of protocol P1 and rule 8 of protocol FC1. If
this page and a frozen rule differ, the frozen rule wins.

## How the lab learns of it

- The daily routine reads the SEC filing list of Roundhill ETF Trust once a day (`definedtarget/forward/closurewatch.py`).
  A new filing that names XX gives a STOP with its link. A filing that announces the closure of other funds also gives one.
  H5 reads the SPY calls of TPAY, XDTE and XPAY, so look for those names too.
- The fund says that it will file a "sticker" (a short supplement) for a new target period. The watch reads those too.
- The routine also gives a STOP if a fund document changes, if the option line changes, or if contracts per share move
  without a flow.
- If the watch cannot read a new filing, a STOP on that day gives its link. Open the link and look for XX.
- In its first run on real filings (December 2026), the watch read the filing list, but SEC refused the document (HTTP
  403). So expect to open each link in a browser. The document was a supplement for another fund. It did not concern XX.
- While the watch cannot see something, the daily note says so, and once a week a STOP asks for a check by hand.

A STOP is a reason to read the filing. It is not proof. Read the filing before you do a step below.

## Which rule applies to which event

| Event | Open hypotheses (P1, "Void events") | The FC1 month of the event (rule 8) |
|---|---|---|
| XX announces a closure | No change on that day. P1 names the closure, not the notice | Void |
| XX closes or liquidates | Void for each affected one with a review date after the event | Void: the last NAV never appears |
| XX rolls or changes its option | Void for each affected one with a review date after the event | Void |
| XX reverse-splits | Void for each affected one with a review date after the event | Void |
| XX splits (more shares) | P1 does not name it: no change | Void |
| XX pays a distribution | P1 does not name it: no change | Void |
| A creation or a redemption | No change | No change |

So the day of the notice and the day of the closure are two different events. The notice ends the FC1 month. Only the
closure, liquidation, roll or reverse split ends the hypotheses.

## The hypotheses

**A verdict in the ledger stands.** The ledger only grows. A later event never changes a verdict, and no verdict receives a
correction. A hypothesis with a review date on or before the day of the event also keeps its test. Its verdict comes
from the data of its own review date. If a small sample moved a review to a later date, that later date counts.

**These go void if they are still open:** H1 to H19, except H7 and H7a. The verdict names the event.
`scripts/verdicts.py` gives the word "void" on the review date of each one, not on the day of the event.

- H1 and H9 have no fixed review date. If the 15th creation event did not come first, they read "void" on 2027-10-14.
- H5, H12 and H17 could use data that remain after XX. H5 and H12 read marks of other funds in the issuer's file. H17
  tests a listed call. The verdict script gives them "void" too, and P1 says that no judgment overrides the script.
- Other funds can close first. H5 reads the SPY calls of TPAY, XDTE and XPAY. H12 read a box of four SPY options in the
  fund XBOX. That box left the issuer's file after the 2026-12-14 close. H12 already had its minimum of 40 closes then.
  Protocol P2 lets a box in another fund of the issuer count, and it treats a close without a box as absent.

**These continue:** H7, H7a, H20 and H21. H7 and H7a read only closes of the S&P 500 and SPY. H20 and H21 read only listed
S&P 500 options. No event of the fund changes these data.

## The monthly forecasts (FC1 and FC2)

- The forecast entry stays in `forward/forecast_log.jsonl`. Nobody deletes or edits it.
- The outcome entry of the month with the event records "void" and the reason. Rule 8 covers M1 to M6, because FC2 uses
  the FC1 rules 1, 2, 5, 7 and 8 without change.
- An outcome entry that the log already holds stands.
- No origin drops out (rule 1). After a notice, the next origin still gets its forecast while the issuer publishes the
  inputs. If NAV(T) never appears, that month is void.
- After the closure, NAV(t) never appears, so each remaining month is void. Rule 8 asks for an outcome entry with "void"
  and the reason for each of these months. Every origin counts (rule 1), and the reports of rule 9 count these entries.
- **The code cannot write these entries yet.** The log refuses an outcome without its forecast. Change the code before the
  first deadline of such a month. The owner approves the change. Until then the daily routine gives STOPs for late entries.
- After a roll or a reverse split, the fund continues and so do the origins. The code holds the strike and expiry of the
  present option. Check it before the next origin.

## What to do, and by when

**On the day of the STOP**

1. Read the filing at its link. Write down four dates: the notice, the last trading day, the liquidation and the payment.
2. Run `py -I scripts\capture.py --docs`. It saves the fund's documents again.
3. Back up `data/forecasts/`. The public log is useless without those files.
4. Do not write the notice in `data/external/void_events.csv`. A row there voids each affected hypothesis with a review
   date after the date in the row. P1 does not void a hypothesis for a notice.

**At the next FC1 deadline** (the end of the second NYSE session after the target close)

5. Run `py -I scripts\forecast_check.py outcome --origin <date> --void "<event, date and SEC link>"`.

**Every session until the last one**

6. Run the daily routine. The issuer overwrites three files each day: the NAV snapshot, the reference closes and the
   bid/ask file. Nobody can get a missed day again.
7. Run `py -I scripts\capture_flex.py`. The reports of Cboe show the price at which the fund sells its options.
8. Keep the daily listed-option capture on. It gives the market price of a similar call on the same closes.

**Before the end of the last trading day**

9. Save the full NAV history, every holdings file and the fund's web page. The issuer can remove them after the closure.
   All of these stay in the private `data/` folder.

**On the day of the closure, roll or reverse split**

10. Add one row to `data/external/void_events.csv`: the date of that event, the event, and the SEC link as the source.
11. Run `py -I scripts\daily.py` on the same day. It saves a dated copy, and each review reads the copy of its own date.
    A roll or a reverse split also shows in the data without this row.

**In the weeks after the closure**

12. Change the code of the forecast log, so that it accepts a void outcome for a month without a forecast (rule 8). Then
    record each remaining month by its deadline.
13. Save the final payment per share, with its source.
14. Save the last reports of Cboe, which arrive on the next trading day.
15. Look for the last N-PORT and N-CSR reports of the fund by hand. The watch treats these forms as routine.

**On each review date that remains**

16. Run `py -I scripts\verdicts.py --record due`. Then write `forward/HYPOTHESES.md` again with `definedtarget.ledger.render`.

P1 does not say which day counts if a filing gives a last trading day and a later liquidation day. This matters only for a
review date between the two. Before that review date, the owner decides, and the source column of the row gives the reason.

## The final report

The lab publishes one report after the final payment. It holds derived numbers only, because the files of the issuer,
Cboe and TradingView stay private. It contains:

- the event, its dates and its SEC links;
- each hypothesis with its verdict: pass, fail, inconclusive, void or still open;
- the FC1 and FC2 summary (`py -I scripts\forecast_check.py summary`), and the void months with their reasons;
- the last mark against the price at which the fund sold its options, and the final payment against the last NAV;
- what the short life of the fund leaves untested, first of all the payoff at expiry;
- the check of the hash chains of both logs.

A void verdict is not a pass and not a fail. The report shows the void ones next to the others.

## What still works without the fund

- **The listed calls.** H20 and H21 continue, and so does the volatility model of [MODELS.md](MODELS.md). They need the daily
  option quotes, not XX.
- **The index checks.** H7 and H7a continue until 2030.
- **The simulator and the engine.** They need a strike, an expiry, a cash part, a fee and market data. No part needs a
  live fund.
- **Sister funds.** A new fund of this type needs a new file next to `definedtarget/funds/xx.json`. The holdings files of
  the issuer show the marks of its other option funds too.
- **A new forward test.** It needs a new protocol with its own freeze date. It never takes over an old hypothesis, and it
  never counts a close from before its freeze.
