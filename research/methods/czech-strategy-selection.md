# Could the team have chosen the winning strategy before the month began?

**At €2/MWh, the strategy with the highest accumulated score before each new month was the four-week median every time.** Following it from April through 25 November earned €78,038, versus €74,279 for sticking with the four-week mean. Choosing each month's winner *after* seeing that month's prices would give €99,500. The €21,463 gap measures the cost of assuming a bidder could recognize the winning regime in advance. All results here still assume full auction fills and automatic settlement at OTE’s standard continuous index. [Monthly replay](replay_strategy_selection.py) · [Trade-level exit comparison](czech-trade-windows.md)

## What a bidder could select at month start

The three initial training months supplied 87 eligible delivery days by the first decision. Each subsequent month adds completed observations, with a two-calendar-day lag at its first delivery date. The evaluation has 234 eligible days and 22,464 quarters. The independent monthly selection at the €10 cost always chose the unrestricted-side strategy that trades exactly the daily volume of the matched mean-based pairs. That volume control was developed after inspection in the earlier study. It belongs in this retrospective candidate set, and has no forward track record. [Candidate definitions](czech-adaptive-strategies.md)

| Delivery month in 2026 | Prior / scoring days | Past-selected at €2 | Best that month at €2, known afterward | Past-selected at €10 | Best that month at €10, known afterward |
|---|---:|---:|---|---:|---|
| April | 87 / 29 | €9,723 | Median, €9,723 | €1,040 | Same-volume control, €1,040 |
| May | 115 / 31 | €9,826 | Median, €9,826 | €526 | Daily pairs, €2,252 |
| June | 146 / 30 | €7,329 | Seven-day half-life, €10,542 | €1,982 | Same-volume control, €1,982 |
| July | 176 / 31 | €8,256 | Weekday/weekend profile, €8,396 | −€657 | No trade, €0 |
| August | 207 / 31 | €12,868 | Mean, €14,249 | €3,143 | Daily pairs, €3,223 |
| September | 238 / 30 | €14,877 | Mean, €15,860 | €3,771 | Same-volume control, €3,771 |
| October | 268 / 28 | €12,590 | Mean, €13,467 | €2,106 | Same-volume control, €2,106 |
| November 2–25 | 296 / 24 | €2,568 | Previous week, €17,437 | −€2,800 | Previous week, €149 |

The monthly rule never switched at either fee. Its expanding history kept favoring past leaders even in November. At €2 the best single policy over the full evaluation, identifiable afterward, was the earlier 14-day adaptive rule at €81,661. At the higher fee, fixed daily pairs earned the most (€10,835). Hindsight monthly selection at €10 earned €14,523. The score objective is total euros. A team judged on drawdown, collateral usage or rejected orders has a different selection problem.

| Policy fixed for the evaluation | MWh | Net at €2 | Daily-close drawdown at €2 | Net at €10 | Daily-close drawdown at €10 |
|---|---:|---:|---:|---:|---:|
| Four-week mean | 18,026 | €74,279 | €5,997 | −€69,930 | €69,930 |
| Four-week median (monthly pick at €2) | 16,979 | €78,038 | €4,489 | −€57,794 | €57,830 |
| Previous week | 20,174 | €24,095 | €9,936 | −€137,297 | €137,872 |
| 14-day adaptive rule | 18,354 | €81,661 | €4,570 | −€65,171 | €65,685 |
| Daily matched pairs, four-week mean | 5,582 | €55,491 | €884 | €10,835 | €2,325 |
| Unrestricted sides at the same volume (monthly pick at €10) | 5,582 | €53,768 | €3,153 | €9,112 | €5,432 |
| No trade | 0 | €0 | €0 | €0 | €0 |

## How convincing is the lead after comparing 16 policies?

For each day, subtract the four-week mean's net euros from each alternative's. Resample the whole vector together in blocks of consecutive calendar days, avoiding gaps. Use 10,000 draws with seed 17. Compute centered bootstrap errors, divide each by its bootstrap standard deviation, and take the 95th percentile of the largest absolute standardized error across the 15 alternatives. This gives **approximate simultaneous two-sided bounds** for the average differences on this sample. Individual bounds use the centered basic bootstrap. The bands account for comparing this family at each fee. Earlier design choices, trying different families, changing execution assumptions and the two fee scenarios together remain outside that adjustment. Statistical work on testing multiple trading rules motivates using paired joint draws. [White, *A Reality Check for Data Snooping*](https://users.ssc.wisc.edu/~behansen/718/White2000.pdf) · [Romano and Wolf, family-wise inference](https://www.ssc.wisc.edu/~bhansen/718/RomanoWolf2005.pdf)

| Candidate minus four-week mean | Cost | Average difference €/day | Individual 95%, 7-day blocks | Family 95%, 7-day blocks | Family 95%, 14-day blocks |
|---|---:|---:|---:|---:|---:|
| Median | €2 | +16 | −22 to +52 | −36 to +68 | −33 to +65 |
| 14-day adaptive rule | €2 | +32 | −54 to +94 | −75 to +138 | −85 to +148 |
| Daily pairs | €2 | −80 | −149 to −17 | −173 to +13 | −178 to +18 |
| Median | €10 | +52 | +12 to +89 | −2 to +106 | approximately 0 (−0.22) to +104 |
| Daily pairs | €10 | +345 | +274 to +408 | +250 to +440 | +250 to +440 |
| No trade | €10 | +299 | +201 to +387 | +167 to +431 | +162 to +436 |

At €2, none of the 15 alternatives had a positive lower simultaneous bound against the mean. At €10, agreement-only, both small paired portfolios, the matched-volume unrestricted portfolio and even no trade cleared that hurdle for both block lengths. That is evidence of a turnover problem with the unrestricted mean under these assumptions. It does not establish a universal fee, an executable profit, or a specific paired strategy's advantage over abstention. The high-cost experiment preserves the original €2 entry hurdles to isolate the fee and selection effects.

## First locked forward observation

On **28 November 2026 at 11:57:56 UTC** we froze twelve 1 MWh paper purchases and twelve 1 MWh paper sales for 30 November, before the 29 November noon Prague auction gate. The rule ranks the mean signed spread by quarter using 31 October–27 November, the last 28 completed delivery dates available for this freeze. Its predicted gross was €277.49, giving forecast net of €229.49 at €2/MWh or €37.49 at €10/MWh. **Realized cash is pending delivery.** The machine-readable record contains delivery times, directions, forecasts, the input digest and generation timestamp. The grader reads the frozen directions directly. [Frozen paper instructions](paper-orders-2026-11-30.json) · [Public commit](https://github.com/Krzysztof-Ad/SFHackathon/commit/41b8b9d) · [OTE gates](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets)

Freezing a day early changes the historical information set. With the same one-day extra lag, daily pairs earned €43,124 / €26,086 / €2,450 at €2 across January–July, August–October and November, compared with €43,836 / €25,592 / €2,669 normally. At €10 the delayed rule earned €4,324 / €8,998 / −€1,902. These figures situate the frozen forecast. One future day can check the workflow and record a real forecast error. It cannot validate the strategy across seasons.

## Decision specified before scoring

Use the previously published 16 Czech directional and portfolio policies without changing their €2/MWh entry hurdles. Score each on the same dates and marks as [[czech-adaptive-strategies]]. At the **first auction decision for each delivery month**, select the policy with the largest cumulative net euros since 1 January, counting completed delivery days only through the first of that month minus two calendar days. Keep that policy for the entire delivery month, while its own signals update normally. Prefer the first policy in the published replay order on an exact tie. Use January–March for initial selection. Evaluate monthly from April through 25 November 2026. The primary comparison is selected net euros versus committing to the four-week mean for the whole evaluation.

- Score a separate monthly selection with €10/MWh in all-in costs on the same original orders, including the option to abstain. Compare with the fixed mean, median, weekly and mean-based matched-pair rules at both costs.
- Show the policy that would have won each month with hindsight, the best single policy across the evaluation, and how much the feasible selector earned. Compute peak-to-trough daily-close drawdown and turnover.
- On the common April–November evaluation dates, resample contiguous seven-day blocks of the **whole vector** of each candidate’s daily net difference versus the four-week mean. Compare individual and simultaneous 95% intervals across the 15 alternatives. Repeat the simultaneous inference with 14-day blocks. This is a historical sensitivity analysis for the already explored family of policies and cost assumptions. A new sample remains necessary.
- Freeze one new paper portfolio for delivery on 30 November while its day-ahead gate is still open. Use the four-week mean's 12-pair rule and a €2 hurdle. Use only complete daily prices through Friday 27 November, giving a one-day older signal than the usual D−2 cutoff. Run the same one-day information delay on historical matched-pair positions for context. A price pair, allocation, or cash result for 30 November is not needed to freeze those instructions.

Prior historical work already used all 2026 evaluation periods. The monthly experiment tests the consequences of a rule with past-only selections. It cannot turn an explored market into a prospective test. [Existing replay](czech-adaptive-strategies.md)


## Reproduce

Use the two extracted English OTE V0 workbooks and environment described in [[czech-spread-model-comparison]]. The selection script prints the monthly decisions, all policy scores, joint intervals and the extra-lag comparison. For the prospective card the separate script reads OTE’s dated public day-ahead price and continuous weighted price tables, checks the displayed delivery date and requires a complete 96-quarter day. The paper runner supports ordinary-day input windows. HTML is cached in a caller-supplied directory. The locked JSON supplies the signed volumes when grading. [Public DA results for the last input date](https://www.ote-cr.cz/en/short-term-markets/electricity/day-ahead-market?date=2026-11-27) · [Continuous results for that date](https://www.ote-cr.cz/en/short-term-markets/electricity/intra-day-market?date=2026-11-27)

```sh
python3 research/methods/replay_strategy_selection.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx
# After the delivery day, with Beautiful Soup 4 and the replay dependencies installed
python3 research/methods/paper_spread_day.py --score research/methods/paper-orders-2026-11-30.json --cache /tmp/ote-paper-pages
```

As an arithmetic check on the scorer, a hypothetical 1 MWh auction buy at 00:00 on 27 November has DA €235.43 and intraday €245.18. The scorer returns €9.75 gross and €7.75 net at €2. This check uses a completed historical day.
