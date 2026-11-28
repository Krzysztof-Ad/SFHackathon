# One Czech trading day, measured two ways

On Friday 27 November 2026, the Czech intraday weighted average finished above the day-ahead auction price in **47 of 96** delivery quarters and below it in **49**. A hypothetical purchase of 1 MWh in every quarter, marked against that average, would have lost **€153.79** before costs. This is a worked example of how to reconstruct a score from public data. One day cannot establish whether a strategy has an edge. [OTE day-ahead results, 27 November](https://www.ote-cr.cz/en/short-term-markets/electricity/day-ahead-market?date=2026-11-27) · [OTE continuous intraday results, same day](https://www.ote-cr.cz/en/short-term-markets/electricity/intra-day-market?date=2026-11-27)

## Reconstruct a position

Take the published 15-minute Czech day-ahead price as the entry. Define the spread as the continuous intraday weighted average less that entry. A positive spread benefits a buyer in the auction. A seller has the opposite exposure. All prices below are in €/MWh, and the times are local delivery starts in Prague.

| Delivery start | Auction | Intraday weighted average | Intraday last trade | Buyer’s spread at weighted average |
|---|---:|---:|---:|---:|
| 00:00 | 235.43 | 245.18 | 258.49 | +9.75 |
| 00:15 | 243.79 | 242.67 | 245.52 | −1.12 |
| 06:00 | 245.39 | 293.27 | 260.57 | +47.88 |
| 09:00 | 402.83 | 350.26 | 367.00 | −52.57 |

The **00:15** quarter shows why the scoring rule matters. Buying 4 MW for 15 minutes buys 1 MWh. The same accepted purchase at €243.79 loses €1.12 if the mark is the weighted average and gains €1.73 if the mark is the last trade. Neither statistic promises that another 1 MWh could have been sold there. OTE's quarter-hour intraday report includes standard hourly and quarterly contracts. [OTE intraday table and report description](https://www.ote-cr.cz/en/short-term-markets/electricity/intra-day-market?date=2026-11-27)

## Reproduce the daily arithmetic

1. Open the two dated OTE tables. Select the CZ **15min price** in the auction table and **Weighted average of the prices** in the intraday table. Both pages also link their dated downloads.
2. Match the 96 rows by delivery date and interval start. The two HTML tables label the end of the final interval differently, as midnight or 24:00. On a daylight-saving transition use an offset-aware interval key, since a local start time can repeat.
3. Subtract the auction price from the weighted average in each matched row. The minimum is −€52.57/MWh at 09:00 and the maximum is +€47.88/MWh at 06:00. Multiply each spread by signed, accepted MWh and sum. The example commits +1 MWh each time, or 96 MWh over the day. An order of +1 **MW** each time would have one quarter of that exposure.
4. As a hindsight comparison, choosing the winning side for exactly 1 MWh in every interval gives the sum of absolute spreads, €1,294.45. A flat position gives €0. Both comparisons assume unrestricted sides, no fees, full auction acceptance and automatic settlement at the index. The first uses the answer to choose the side and belongs outside strategy rankings.

For the actual competition, replace the entry, acceptance, quantity unit, costs and mark with the organizer's definitions before interpreting any analogous result.
