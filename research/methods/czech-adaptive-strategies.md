# Can a Czech auction strategy adapt when the intraday premium changes?

## Experiment specified before scoring

The primary comparison is an additive forecast of **a fast daily spread level plus the slow quarter-hour shape**, against the existing four-week slot mean. The idea is that if the market-wide premium moves up or down, four recent days of system-wide spreads may tell us more about that change than four observations for an individual quarter. Let A be the day-ahead clearing price and I the continuous intraday weighted average. All signals predict I − A for the same Czech delivery quarter. [Original price-only study and OTE archives](czech-spread-model-comparison.md)

Use calendar dates 1 January–31 July 2026 as the primary historical comparison. These dates were used as training history in previous work, but strategy-level outcomes on them were not used to design these rules. Keep 1 August–31 October and 2–25 November separate because earlier results from those periods influenced this research. Use the same eligible quarters as the existing replay, an auction deadline at noon D−1, the previous day's known auction curve and complete intraday spreads only through D−2. Size is at most 1 MWh per quarter against automatic settlement at the published mark. The central trade hurdle and total assumed cost are €2/MWh. Stress costs to €10 on unchanged positions, then also test raising the entry hurdle to €10. Judge the primary comparison on net euros. Report turnover, net euros/MWh, daily loss and drawdown alongside it.

| Rule | Fixed specification |
|---|---|
| Controls | No trade, always buy, always sell, the spread seven days ago and the trailing 28-calendar-day same-slot mean from D−29 through D−2. |
| Fast level + slow shape (primary) | Four-day mean of daily average spreads through D−2, plus the 28-day slot mean minus its across-slot mean. |
| Robust seasonal profile | Median spread for each quarter over the same 28 days. |
| Recent profile | Exponentially weighted per-quarter mean with a seven-day half-life and history through D−2. |
| Calendar profile | Average the trailing 28-day slot mean and the trailing 56-day same-slot average for the same weekday/weekend class. |
| Similar auction days | Find five days among the previous 84 calendar days through D−2 with the same weekday/weekend class and the smallest mean absolute difference between their *previous-day* auction curve and today's known D−1 curve. Average those five realized spread profiles. |
| Fixed blend | Give the slot mean and previous-week spread equal weight before applying the hurdle. |
| Adaptive choice | For each delivery day choose the slot or weekly expert with the higher total simulated net at €2 across the preceding 14 calendar days ending D−2, using their recorded forecasts and eligible realized outcomes. On ties use the slot rule. |
| Agreement | Take the slot rule's side only when both the weekly and slot forecasts exceed the hurdle in that same direction. |
| Energy-neutral pairs | Use the additive forecast to rank the day's quarters. Pair the strongest eligible buys with the strongest eligible sales, up to 12 of each, giving zero net MWh for the day. Repeat with the slot forecast as a matched constraint control. All pairs have two interval exposures. |

The primary uncertainty calculation resamples the *paired daily difference* in contiguous seven-day blocks. The other strategies are exploratory comparisons. All use interchangeable historical index marks. Gate-time data revisions, refusal of orders and executable resale prices are separate questions. [OTE market parameters](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets)
