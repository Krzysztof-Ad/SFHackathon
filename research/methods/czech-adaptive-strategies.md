# Can a Czech auction strategy adapt when the intraday premium changes?

**For an automatic settlement at OTE’s continuous intraday weighted average, keep the four-week mean, the four-week median and a selective daily portfolio as distinct candidates.** The median had the highest net cash in the new January–July comparison. The mean led the unrestricted rules in August–October, and last week’s spread led in November. The new fast-level forecast lost to the mean in every window. The portfolio with matched buys and sells earned more per traded MWh and had a smaller daily-close drawdown than the rule that switched forecasts based on recent profits in January–July. [Replay and monthly results generator](replay_adaptive_strategies.py)

## Performance on a common set of delivery quarters

The columns below use **19,968, 8,544 and 2,304 quarters** respectively, or 208, 89 and 24 delivery days. Each filled quarter is 1 MWh (a 4 MW position for 15 minutes). Each total is euros at €2 per traded MWh across both legs combined. Cash is calculated from the published index and full acceptance is assumed. Drawdown is the largest peak-to-subsequent-trough loss in daily cumulative net cash, including a starting value of zero. Intraday collateral needs or losses can be higher.

| Forecast or portfolio rule | Jan–Jul net € | Aug–Oct net € | Nov 2–25 net € | Jan–Jul traded MWh | Jan–Jul max drawdown € |
|---|---:|---:|---:|---:|---:|
| No trade | 0 | 0 | 0 | 0 | 0 |
| Always buy | −49,544 | 1,065 | −19,248 | 19,968 | 65,678 |
| Always sell | −30,328 | −35,241 | 10,032 | 19,968 | 36,465 |
| Four-week mean | 57,870 | **43,576** | −1,262 | 15,111 | 6,045 |
| Same quarter last week | 3,066 | 4,057 | **17,437** | 17,440 | 10,621 |
| Fast daily level + slow quarter-hour shape | 48,513 | 29,721 | −3,319 | 16,768 | 10,614 |
| Four-week median | **61,978** | 40,336 | 2,568 | 14,240 | 1,504 |
| Seven-day half-life | 55,587 | 36,333 | 8,424 | 15,151 | 4,853 |
| Weekday/weekend profile | 55,904 | 42,613 | 49 | 14,501 | 3,524 |
| Five similar auction days | 41,596 | 20,999 | 5,452 | 16,262 | 4,458 |
| Equal-weight mean and weekly forecasts | 28,721 | 19,185 | 14,169 | 16,370 | 5,505 |
| Choose the recently better rule | 50,667 | **43,576** | 10,082 | 15,367 | 7,651 |
| Trade only where mean and weekly forecasts agree | 40,572 | 28,870 | 8,951 | 9,261 | 3,304 |
| Daily matched buys and sells, fast level + slow shape | 36,726 | 22,904 | 1,952 | 4,062 | 280 |
| Daily matched buys and sells, four-week mean | 43,836 | 25,592 | 2,669 | 4,850 | 280 |
| Unrestricted sides at the same daily volume as mean-based pairs¹ | 44,057 | 26,108 | 1,536 | 4,850 | 2,105 |

¹ Added after the first comparison to distinguish the effect of the daily position count from the effect of matching buys and sells. Each day it takes the same number of positions as the mean-based pairs, using the largest absolute mean forecasts regardless of side. All other rules were specified before their results were scored. [Initial specification](https://github.com/Krzysztof-Ad/SFHackathon/blob/b6a9233/research/methods/czech-adaptive-strategies.md)

![Daily cumulative simulated net cash at two all-in costs](czech-spread-policy-cash.png)

The chart applies both costs to identical positions on the 321 commonly eligible dates. August and November continue the cumulative total here. The tables start each evaluation window separately.

## Which differences matter for a bid?

**Forecast choice.** The four-week median earned €4,108 more than the mean on 871 fewer MWh in January–July. It had 167 profitable days versus 157 for the mean and a much smaller drawdown, though its worst day was slightly worse (−€1,328 versus −€1,265). A median reduces the influence of a few extreme observations. For a skewed distribution the expected financial gain still depends on their magnitude, which helps explain why the median need not win elsewhere. The adaptive rule selected the slot forecast throughout the eligible August–October trades and lagged the weekly rule after the November shift. A retrospective switch to the winner of each period would overstate what a bidder could earn.

**The primary hypothesis failed its head-to-head.** Adding the four-day system level lost €9,358 versus the slot mean in January–July, an average difference of **−€44.99/day**. A paired moving-block resample of 10,000 sets of contiguous observed weeks (seed 17, no block crossing omitted dates) gave a central 95% range of **−€151.83 to +€54.45/day**. The August–October difference was −€155.68/day and the November difference −€85.68/day. Changing a shared level can reverse many quarter-hour positions together. January–July’s worst day for the fast-level rule lost €5,531. The primary interval describes sampling variability within this history. The exploratory rankings and subsequent volume control have no multiple-comparison adjustment or prospective confirmation.

**Volume selection and direction.** At €2/MWh, mean-based pairs earned €9.04 per traded MWh in January–July versus €3.83 for the unrestricted four-week mean. Against the same-volume control, both returned about €44,000. The pairs cut daily-close drawdown from €2,105 to €280 and had 191 profitable days versus 172. In November the same comparison was €691 vs €3,153 drawdown. The strongest common result was concentrating volume in quarters with a larger predicted spread. Requiring balanced directions further reduced historical drawdowns. One buy and one sale in *different* quarters offset total daily MWh, while exposure to each quarter’s spread, both fills and both fees remains.

## What happens at €10/MWh?

The first three result columns reprice the original positions at €10/MWh. The last three also raise the entry hurdle from €2 to €10 before choosing positions. The adaptive selector always chooses its expert using the original €2 historical scores. No other policy parameter changes.

| Rule | Fixed positions Jan–Jul | Aug–Oct | Nov | Higher hurdle Jan–Jul | Aug–Oct | Nov |
|---|---:|---:|---:|---:|---:|---:|
| Four-week mean | −63,018 | −14,240 | −17,038 | 3,824 | 6,766 | −4,123 |
| Four-week median | −51,942 | −13,840 | −12,728 | 9,879 | 6,163 | −3,535 |
| Last week | −136,454 | −58,535 | 149 | −68,465 | −38,564 | 2,882 |
| Matched buys and sells, four-week mean | 5,036 | 8,504 | −1,667 | 7,232 | 7,625 | −636 |
| Same-volume unrestricted control | 5,257 | 9,020 | −2,800 | 4,743 | 8,417 | −674 |

At €10 the mean-based pairs kept a positive net for the first two periods even with unchanged orders. In November several price-only strategies needed very different positions to cover that charge. With scarce fills, an energy-neutral pair can become a one-sided exposure. [Limit-bid replay](czech-limit-bid-results.md) · [Sensitivity to the intraday mark](czech-settlement-sensitivity.md)

## Experiment specified before scoring

The primary comparison is an additive forecast of **a fast daily spread level plus the slow quarter-hour shape**, against the existing four-week slot mean. The idea is that if the market-wide premium moves up or down, four recent days of system-wide spreads may tell us more about that change than four observations for an individual quarter. Let A be the day-ahead clearing price and I the continuous intraday weighted average. All signals predict I − A for the same Czech delivery quarter. [Original price-only study and OTE archives](czech-spread-model-comparison.md)

Use calendar dates 1 January–31 July 2026 as the primary historical comparison. These dates were used as training history in previous work, but strategy-level outcomes on them were not used to design these rules. Keep 1 August–31 October and 2–25 November separate because earlier results from those periods influenced this research. Use the same eligible quarters as the existing replay, an auction deadline at noon D−1, the previous day's known auction curve and complete intraday spreads only through D−2. Size is at most 1 MWh per quarter against automatic settlement at the published mark. The central trade hurdle and total assumed cost are €2/MWh. Stress costs to €10 on unchanged positions, then also test raising the entry hurdle to €10. Judge the primary comparison on net euros. Report turnover, net euros/MWh, daily loss and drawdown alongside it.

| Rule | Fixed specification |
|---|---|
| Controls | No trade, always buy, always sell, the spread seven days ago and the trailing 28-calendar-day same-slot mean from D−29 through D−2. |
| Fast level + slow shape (primary) | Four-calendar-day mean of available daily averages through D−2, requiring at least two, plus the 28-day slot mean minus its across-slot mean. |
| Robust seasonal profile | Median spread for each quarter over the same 28 days with at least 20 observations. |
| Recent profile | Exponentially weighted per-quarter mean with a seven-calendar-day half-life, normalized observed weights, at least 20 observations and history through D−2. |
| Calendar profile | Average the trailing 28-day slot mean and the trailing 56-day same-slot average for the same weekday/weekend class, requiring at least five matching observations. |
| Similar auction days | Find five days among the 84 calendar days D−85 through D−2 with the same weekday/weekend class and the smallest mean absolute difference between their *previous-day* auction curve and today's known D−1 curve. Average those five realized spread profiles. |
| Fixed blend | Give the slot mean and previous-week spread equal weight before applying the hurdle. |
| Adaptive choice | For each delivery day choose the slot or weekly expert with the higher total simulated net at €2 across the preceding 14 calendar days ending D−2, using their recorded forecasts and eligible realized outcomes. On ties use the slot rule. |
| Agreement | Take the slot rule's side only when both the weekly and slot forecasts exceed the hurdle in that same direction. |
| Energy-neutral pairs | Use the additive forecast to rank the day's quarters. Pair the strongest eligible buys with the strongest eligible sales, up to 12 of each, giving zero net MWh for the day. Repeat with the slot forecast as a matched constraint control. All pairs have two interval exposures. |

The primary uncertainty calculation resamples the *paired daily difference* in contiguous seven-day blocks. The other strategies are exploratory comparisons. All are scored on the same historical continuous-market index. Gate-time data revisions, refusal of orders and executable resale prices are separate questions. [OTE market parameters](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets)

## Reproduction

Use the English OTE annual V0 workbooks and Python environment linked in the [original comparison](czech-spread-model-comparison.md). The script refuses to score if a forecast is missing from the common sample. Missing clock-change days and required lags exclude 29–31 March, 5 April, 25–27 October and 1 November. January–July was scored retrospectively before advancing to the two known windows. The source data are versioned historical workbooks with incomplete evidence of what was published at each original gate. The optional figure uses Matplotlib.

```sh
python3 research/methods/replay_adaptive_strategies.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx --figure research/methods/czech-spread-policy-cash.png
```

The similar-day idea has also been used to predict next-day electricity price *levels*. Here the distance uses already known auction curves and retrieves realized *spreads*. The decision to compare cash across forecast models follows work on German auction-to-intraday spreads. The figures above are from the Czech replay. [Similar-day forecasting study](https://www.mdpi.com/1996-1073/13/17/4408) · [Maciejowska, Nitka and Weron](https://www.mdpi.com/1996-1073/12/4/631)
