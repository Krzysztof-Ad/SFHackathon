# Does a price-conditional virtual bid transfer to ISO New England?

**The frozen virtual-bid model met the material-outperformance bar in 2025. The 2026 replication missed it.** In ISO New England's Connecticut and Western/Central Massachusetts zones, the candidate beat **7 of 7** competitive controls in 2025 at $1 per cleared MWh plus $0.03 per submitted order. It earned **$22,806.30**, ahead of the strongest competitive control by **$5,209.34 (+29.6%)**. In January–October 2026 it beat **5 of 7**, made **$29,877.90**, and trailed the best control by **$4,037.94 (−11.9%)**. It remained net positive at $3 per cleared MWh in both windows. These are simulated clearings using the prices that settle virtual positions, with costs modeled separately. [Reproduction script](replay_isone_virtuals.py)

## Results on the two untouched windows

| Rule | 2025 net $ | 2025 cleared MWh | 2025 net $/MWh | Jan–Oct 2026 net $ | 2026 cleared MWh | 2026 net $/MWh |
|---|---:|---:|---:|---:|---:|---:|
| **Price-conditional model** | **22,806.30** | 6,152 | **3.71** | 29,877.90 | 5,204 | **5.74** |
| Same-slot spread mean, 28 days | −8,808.16 | 7,292 | −1.21 | 20,310.36 | 6,290 | 3.23 |
| Same-slot spread median, 28 days | 3,608.05 | 7,094 | 0.51 | **33,915.84** | 6,508 | 5.21 |
| Same-slot spread mean, 84 days | −2,827.32 | 6,617 | −0.43 | 24,115.11 | 6,123 | 3.94 |
| Same slot last week | −2,413.76 | 8,059 | −0.30 | 7,181.86 | 6,856 | 1.05 |
| 28-day real-time median limits | 15,470.77 | 7,755 | 1.99 | 33,611.79 | 6,318 | 5.32 |
| 84-day real-time mean limits | 7,984.36 | 8,097 | 0.99 | 26,569.16 | 6,615 | 4.02 |
| Prior auction plus median spread limits | 17,596.96 | 7,630 | 2.31 | 14,074.51 | 6,384 | 2.20 |
| Wide buy | −35,567.79 | 8,544 | −4.16 | −23,406.82 | 7,146 | −3.28 |
| Wide sell | 17,967.15 | 8,544 | 2.10 | 26,884.89 | 7,200 | 3.73 |
| Flat | 0.00 | 0 | — | 0.00 | 0 | — |

- **2025, 356 of 363 ordinary days (98.1%).** The model beat the competitive median by **$19,198.25 (+532.1%)**, with a central 95% block interval of **+$11.92 to +$95.38/day** on an observed +$53.93/day. It beat all seven substantive and all three participation controls, with zero ties. The best substantive control was the two-sided prior auction plus median spread policy. The interval against this best control was **−$39.21 to +$75.17/day**. The wide sell control earned $17,967.15 and the model led it by **$4,839.15 (+26.9%)**.
- **January–October 2026, 300 of 303 ordinary days (99.0%).** The model beat the competitive median by **$5,762.79 (+23.9%)**, below the frozen 25% threshold. The median comparison was +$19.21/day with a 95% block interval of **−$41.61 to +$73.73/day**. It beat five of seven substantive and all three participation controls, with zero ties. Its $5.74/MWh was the highest efficiency, but the leading 28-day spread median cleared 1,304 additional MWh. The daily difference against that highest-total control was −$13.46/day with a 95% block interval of **−$50.96 to +$20.41/day**.

The model submitted 17,084 buy or sell limit orders in 2025 and 14,400 in 2026. The modeled clears were 36.0% and 36.1% of submitted orders, or 72.0% and 72.3% of the available one-MWh zone-hour rights. Showing both counts matters because a conditional policy can submit two mutually exclusive orders on one right. Its daily-close drawdown was $7,478.17 and $5,087.74 across the windows. The worst daily loss was $3,718.97 and $1,869.18. The best competitive controls had drawdowns of $4,284.82 and $2,973.55.

For market context, ISO New England’s 2025 market monitor put actual aggregate virtual supply at **+$2.16/MWh** and virtual demand at **−$3.35/MWh** after net commitment-period compensation (NCPC). Those figures include a different mix of locations and exposures and reflect observed NCPC charges and credits. The candidate’s simulated $3.71/MWh reflects the two studied zones, both sides of the market and modeled costs. They are separate measurements. [2025 Annual Markets Report, p. 160](https://www.iso-ne.com/static-assets/documents/100035/2025-annual-markets-report.pdf)

### Cost and fill sensitivity with the same orders

| Costs and clearing cushion | Candidate 2025 net $ | Signed gap to best substantive $ | Candidate Jan–Oct 2026 net $ | Signed gap to best substantive $ |
|---|---:|---:|---:|---:|
| $1 both sides, strict through | 22,806.30 | +5,209.34 | 29,877.90 | −4,037.94 |
| $3 both sides, strict through | 10,502.30 | +8,165.34 | 19,469.90 | −1,505.89 |
| $7 both sides, strict through | −14,105.70 | +14,077.34 | −1,346.10 | +2,950.11 |
| $3 buy / $5 sell, $1/MWh cushion | −175.70 | +4,659.36 | 9,930.12 | −5,679.53 |
| $5 buy / $3 sell, $1/MWh cushion | 10,870.30 | +12,795.36 | 19,438.12 | +628.28 |

The better results when virtual supply costs less reflect the executed short exposure in these replays. At $7 the candidate leads every active comparator in each period, and flat earns zero. At the base cost, July supplied **$13,941.04** of the 2025 net. In 2026, January and July together supplied **$33,424.76**, with the other months jointly losing $3,546.86. The full monthly comparison, submission counts and fill scenarios are in the replay output.

### Coverage and chronology audit

Both zones had Day-Ahead and Real-Time prices for every ordinary holdout day. The clock-change dates were 9 March and 2 November 2025 and 8 March 2026. Dropping those days from history removed D+1, D+2 and D+7 after each change because the common features require those exact lags. 1 January 2025 was removed separately for the training boundary. Of the two 2024 development fits, the correction changed uncapped cash from $8,475.73 to $8,519.47 and capped cash from $10,731.16 to $10,751.37. The capped version still won selection. In 2025 the correction changed the candidate from $22,816.78 to $22,806.30 and the leading competitive control from $17,632.13 to $17,596.96. It left 2026 untouched. The protocol was frozen in `2464ee4`, then the calendar fix was committed in `1489c8c` before opening the test workbooks.

The test input SHA-256 starts `d9c8d510f4a72904` (2025) and `a0bde63192e03bac` (2026). Development hashes start `db787a1a40c6c39e` (2023) and `977d967792c0d50d` (2024). The archive prices can reflect corrections after the original bids. Historical prices in features stand in for the versions then available, whose timestamps and revisions were absent from the workbooks. [2025 SMD workbook](https://www.iso-ne.com/static-assets/documents/100020/2025_smd_hourly.xlsx) · [2026 SMD workbook](https://www.iso-ne.com/static-assets/documents/100032/2026_smd_hourly.xlsx)

## Holdout protocol frozen before downloading 2025–26 workbooks

New York ISO's official integrated-price archives timed out from this workspace. Use public ISO New England SMD Hourly Data for the Connecticut (CT) and Western/Central Massachusetts (WCMA) load zones. Both are listed in the 2023 and 2024 training workbooks. Use final archived zonal day-ahead LMP and published zonal hourly real-time LMP (mean of the five-minute prices in the hour). Read only actual test delivery dates from two untouched archive years. Score calendar 2025 and **1 January–31 October 2026** as separate chronological replications. Limit the development period to **2023–24**. [ISO New England zonal information](https://www.iso-ne.com/isoexpress/web/reports/pricing/-/tree/zone-info) · [2023 SMD workbook](https://www.iso-ne.com/static-assets/documents/2023/02/2023_smd_hourly.xlsx) · [2024 SMD workbook](https://www.iso-ne.com/static-assets/documents/100008/2024_smd_hourly.xlsx)

ISO New England accepts virtual decrement bids (buy at day-ahead, automatic sell at real-time) and increment offers (sell at day-ahead, automatic buy at real-time). For cleared energy, cash equals the signed difference of the same-hour LMPs at that location. The policy observes D−1 and earlier completed day-ahead prices and D−2 and earlier real-time prices before the D−1 gate. The 2023–24 development and the evaluation use retrospective workbooks without original posting and revision times. The market manual specifies a 10:30 a.m. Eastern gate in the later development year and test period. Use the archive's local date and hour-ending identifiers and omit both Eastern clock-change days in each year regardless of workbook formatting. Omit a day from all scores if either price or any required historical input is unavailable at any of the 48 zone-hours. [ISO New England IMM market primer](https://www.iso-ne.com/static-assets/documents/2023/06/imm-markets-primer.pdf) · [Market Operations Manual revision 61](https://www.iso-ne.com/static-assets/documents/100006/m_11_revision_61_effective_12_5_2023.pdf) · [Market Operations Manual revision 62](https://www.iso-ne.com/static-assets/documents/100020/m_11_revision_62_effective_02_28_25.pdf)

## Orders and comparisons

Each policy can bid **1 MW in each of up to 12 hours per zone** per day. Each day select the 12 largest trailing same-slot mean absolute spreads per zone, clipping historical absolute values at $100/MWh and averaging D−29 to D−2 with at least 20 observations. Break ties by earlier delivery hour. Each of these common bidding rights has at most 1 MWh of cleared exposure. Conditional policies may submit two non-overlapping 1 MW limit orders for a right and pay each order's submission fee. Simulate full fills strictly through the bid price, irrespective of participant priority, market impact or credit. A buy verifies that the published DA LMP is below the maximum and a sell verifies that it is above the minimum. Exact ties remain unfilled because marginal orders may be prorated. Round buy caps down and sell floors up to cents. The simulation's bid price band is −$100 to +$500/MWh. It clips aggressive limits at the boundary and skips limits whose passive price is outside the band. No real-time order or order fill is required to unwind cleared virtual energy. [Price condition and automatic settlement](https://www.iso-ne.com/static-assets/documents/2023/06/imm-markets-primer.pdf) · [ISO New England settlement worked example](https://www.iso-ne.com/static-assets/documents/100029/20251029-02-newem-market-interactions-post.pdf)

**Candidate.** Fit standardized ridge regression (alpha 20) for real-time LMP as a linear function of auction LMP, fixed calendar and zone features, and lagged prices and spreads. Lagged features are prior-day auction, four-day mean auction, that mean minus a trailing 28-day auction median, D−2 real-time, trailing 28-day real-time median, 84-day real-time mean, spread mean over 28 and 84 days, spread median over 28 days, and D−7 spread. All full real-time and spread windows end D−2. Require 20 observations in 28 days, 60 in 84 days, and three in the four-day auction mean. Calendar features are one daily and one annual sine–cosine pair and weekend, with zone pooling and a zone indicator. Fit with the response capped to the range DA − $80/MWh through DA + $80/MWh. At the auction, the clearing price enters only as the price that triggers an already-submitted limit. The computed conditional real-time price is anchored at the known four-day auction average. Use its fitted slope with respect to DA, clipped to [0, 0.95], so the predicted spread falls as DA rises. Solve algebraically for the zero-spread price and place a buy and sell at the prices where the predicted spread exceeds +$2/MWh or falls below −$2/MWh.

**Competitive controls.** Use same-slot spread mean over 28 and 84 days, same-slot spread median over 28 days and last week's same-slot spread. Submit the wide limit on the predicted side only when the spread forecast strictly clears $1/MWh in absolute value. Three competitors receive the same two-sided rights as the candidate and quote $2/MWh either side of their reference. Their reference is the 28-day median real-time price, the 84-day mean real-time price, or D−1 auction plus the 28-day median spread. Also report same-budget wide buy, wide sell, and no trade as directional and participation controls. Those three do not count in the seven-policy substantive majority or median.

**Development choice.** Fit on 2023 and select between the raw and capped target versions by total 2024 net at base costs. Both used the same feature set, bidding logic and rights. On 358 common 2024 days the raw model scored $8,475.73 and the capped model scored $10,731.16. The latter beat six of seven competitive controls, and the best control (28-day spread median) scored $11,690.64. Use the same fit of the chosen capped model on the pooled 2023–24 series in both subsequent windows. The rolling forecast inputs continue to advance through D−2 or D−1 as described.

### Calendar boundary correction locked before opening the downloaded holdouts

The D−1 gate for 1 January occurs before the final day of the preceding fit year has finished. Omit 1 January 2024 from development scores and 1 January 2025 from the first holdout score so neither calendar boundary uses training labels that were then unavailable. Keep the pooled 2023–24 fit, the January 2026 boundary, the two-zone universe and all order and success criteria. Measure any change from the original frozen replay alongside the corrected result. Keep the omitted day in the coverage denominator for each annual window.

## Decision and cost sensitivity

Base cost is **$0.03 per submitted 1 MW side-hour and $1 per cleared MWh**. These are modeling scenarios. ISO New England charges submitted and cleared virtual transaction fees and allocates some uplift costs. The test lacks the participant invoices, collateral costs and exact cost allocations required for all-in economics. Reprice fixed limits at $3 and $7 per cleared MWh, and separately at $3 buy/$5 sell and $5 buy/$3 sell with a $1/MWh adverse fill cushion on both sides. The cushion removes orders with marginally better prices and supplies a sensitivity for unobserved fills. [ISO New England Energy Administration Service](https://www.iso-ne.com/markets-operations/settlements/understand-bill/item-descriptions/schedule2) · [ISO New England worked fee and NCPC example](https://www.iso-ne.com/static-assets/documents/100033/20260325-02-newem-market-interactions-print.pdf)

Each holdout needs at least 90% scored ordinary days. At the base cost, a material result requires positive total candidate cash, at least five of seven competitive controls beaten with zero credit for ties, and at least the greater of **$2,000 or 25% of the absolute median benchmark total** above that median. The paired central 95% interval for mean daily advantage over the median benchmark must have positive lower endpoint. Use moving seven-day blocks, 10,000 draws, seed 17, without sampling across omitted dates. Report signed absolute and relative cash versus the best control and the median, dollar per MWh, submitted and cleared counts, best and worst stress performance, and monthly cash in both periods. An interval against a selected benchmark describes this history. A replicated success requires meeting the stated bar in both windows.

```sh
python3 research/methods/replay_isone_virtuals.py /tmp/sfh-isone --development
python3 research/methods/replay_isone_virtuals.py /tmp/sfh-isone
```

## Earlier market regime locked before downloading 2019–22 workbooks

Use the same model specification selected in 2024 (capped target and alpha 20), zones, feature inputs, limit rules, competition, cost scenarios, success threshold and calendar handling. Fit only on the official 2019–20 SMD workbooks. Score **2021 and 2022** separately. Omit 1 January 2021 from the first score, with the same training calendar boundary rule. No model selection or adjustment based on the older data. These are earlier out-of-sample regime checks chosen after seeing the modern holdout results. Report each year's monthly concentration and show **23–27 December 2022** separately from the rest of that year. Winter Storm Elliott is identified independently in the ISO's market monitoring report. Use the full year, including the storm, for the frozen primary comparison. [ISO New England zonal workbook catalogue](https://www.iso-ne.com/isoexpress/web/reports/pricing/-/tree/zone-info) · [ISO New England 2022 market monitor](https://www.iso-ne.com/static-assets/documents/2023/06/2022-annual-markets-report.pdf) · [External market monitor on Winter Storm Elliott](https://www.iso-ne.com/static-assets/documents/2023/09/iso-ne-2022-emm-report-final.pdf)

```sh
python3 research/methods/replay_isone_virtuals.py /tmp/sfh-isone --regime-stress
```

### Earlier regime results

**2022 met the frozen bar. 2021 fell just short.** The candidate led all seven competitive and all three participation controls by total cash in both earlier years, with zero ties. Across all four ISO New England windows it led every competitive control by total cash in three and met the full bar in two. The evidence shows sensitivity to the year and costs.

| Rule | 2021 net $ | 2021 MWh | 2022 net $ | 2022 MWh |
|---|---:|---:|---:|---:|
| **Price-conditional model** | **4,873.23** | 3,863 | **17,535.64** | 7,061 |
| Same-slot spread mean, 28 days | −3,965.54 | 7,181 | 10,423.75 | 7,862 |
| Same-slot spread median, 28 days | 2,343.39 | 7,131 | 15,364.07 | 7,894 |
| Same-slot spread mean, 84 days | −3,191.80 | 6,276 | 16,318.35 | 7,410 |
| Same slot last week | −1,991.70 | 7,884 | −8,237.02 | 8,204 |
| 28-day real-time median limits | −4,559.91 | 7,233 | −13,926.73 | 8,009 |
| 84-day real-time mean limits | −6,092.44 | 7,592 | −22,716.03 | 8,228 |
| Prior auction plus median spread limits | −511.09 | 7,246 | −15,418.04 | 7,794 |
| Wide buy | −22,139.71 | 8,544 | −18,049.77 | 8,568 |
| Wide sell | 4,539.07 | 8,544 | 399.69 | 8,568 |
| Flat | 0.00 | 0 | 0.00 | 0 |

- **2021, 356 of 363 ordinary days (98.1%).** The candidate netted $1.26/MWh and beat the competitive median by **$8,065.03**, or +$22.65/day. The central 95% block interval was **−$0.72 to +$44.52/day**. The candidate led the best competitive rule by **$2,529.84 (+108.0%)** with an interval of **−$9.03 to +$24.93/day**. Wide sell was the strongest of all controls, trailing the candidate by $334.16 (7.4%). October and December contributed $4,480.70 (91.9% of candidate net). The candidate cleared 3,863 MWh on 16,827 submissions. Its drawdown was $2,654.08.
- **2022, 357 of 363 ordinary days (98.3%).** The candidate netted $2.48/MWh and beat the competitive median by **$25,772.66**, or +$72.19/day, with a 95% block interval of **+$0.99 to +$150.86/day**. The candidate led the best competitive rule by **$1,217.29 (+7.5%)** with an interval of **−$64.59 to +$54.87/day**. September, February and December contributed $13,644.24 (77.8% of candidate net). The candidate cleared 7,061 MWh on 14,892 submissions. Its drawdown was $4,991.92.

| Scenario | Candidate 2021 net $ | Gap to best competitive $ | Candidate 2022 net $ | Gap to best competitive $ |
|---|---:|---:|---:|---:|
| $1 both sides, strict through | 4,873.23 | +2,529.84 | 17,535.64 | +1,217.29 |
| $3 both sides, strict through | −2,852.77 | +9,065.84 | 3,413.64 | +1,915.29 |
| $7 both sides, strict through | −18,304.77 | +22,137.84 | −24,830.36 | +3,311.29 |
| $3 buy / $5 sell, $1/MWh cushion | −9,975.83 | +12,047.13 | −9,612.07 | −1,720.42 |
| $5 buy / $3 sell, $1/MWh cushion | −3,305.83 | +10,256.78 | 3,577.93 | +7,095.86 |

The 23–27 December 2022 storm contributed **+$2,302.36**, 13.1% of the candidate's year. The full-year best 84-day spread mean contributed +$3,726.77 during the storm and stayed behind the candidate on the rest of the year ($12,591.58 vs $15,233.28). In the descriptive ranking that excludes the storm, the 28-day spread median leads with **$22,104.99**, ahead of the candidate by **$6,871.71**. This comparison preserves the historical orders and removes realized cash for those dates. The model's conditional slope reached the preset 0.95 cap for both older holdouts, compared with 0.806 in the later fit. This widened its entry band around the no-spread reference. [Elliott market conditions](https://www.iso-ne.com/static-assets/documents/2023/06/2022-annual-markets-report.pdf) · [Reproduction script](replay_isone_virtuals.py)

The earlier-regime lock is commit `63e409f`. Input SHA-256 prefixes are `f48acf50ba334679` (2019), `0d18655baa42ba87` (2020), `e54535a1f9d95541` (2021) and `051d0cbdc55e5b8a` (2022). [2019 SMD](https://www.iso-ne.com/static-assets/documents/2019/02/2019_smd_hourly.xlsx) · [2020 SMD](https://www.iso-ne.com/static-assets/documents/2020/02/2020_smd_hourly.xlsx) · [2021 SMD](https://www.iso-ne.com/static-assets/documents/2021/02/2021_smd_hourly.xlsx) · [2022 SMD](https://www.iso-ne.com/static-assets/documents/2022/02/2022_smd_hourly.xlsx)
