# Independent market strategy comparison

**Keep the incumbent live. Keep the conditional model as the primary paper challenger.** It won the prespecified validation comparison and the final historical comparison. The revision model made the most money across 80 released live auctions. In the three rounds where all candidate books were saved before the auction deadline, the incumbent earned €61,804 and the strongest challenger earned €22,854. Three rounds offer little precision on the long-run ranking. [Selection record](results/selection.md) · [Prospective daily results](results/forward/daily.csv)

## What the books earned

Amounts are cumulative EUR at up to 20 MW per hourly product per side. Each candidate row uses auction-curve insertion and the recorded settlement price. The incumbent row uses the team's released fills and P&L across the strategy versions and sizes actually played. An incumbent order could be as small as 1 MW. [Daily historical results](results/holdout_daily.csv) · [Daily live results](results/live_daily.csv)

| Book | Validation, 165 days | Historical holdout, 91 days | Released live replay, 80 days | Predeadline paper books, 3 days |
|---|---:|---:|---:|---:|
| Conditional settlement | €716,770 | **€558,653** | €366,051 | €8,102 |
| Forecast revisions | €711,714 | €382,914 | **€418,955** | €16,997 |
| Historical analogs | €650,142 | €241,829 | €313,510 | **€22,854** |
| Always buy | −€577,765 | €509,879 | €197,527 | — |
| Always sell | €550,016 | −€521,830 | −€208,912 | — |
| Two limits around historical hourly average settlement | −€447,634 | €215,546 | −€27,672 | — |
| Incumbent actual | — | — | €101,058 | **€61,804** |

![Cumulative P&L by book in the historical holdout and the released live replay](results/cumulative.png)

The conditional model earned €48,775 more than always buying in the historical holdout. Its paired seven-day block interval for the difference was −€4,488 to +€6,825 per day. The analogous live interval was −€3,650 to +€8,275 per day. Its live advantage over remaining flat was +€4,576 per day, with a €1,867 to €7,458 interval. The revision model led conditional by €52,904 over the 80 days, largely from January and February. During March 1–21, analog earned €43,430, conditional €31,711 and revision €6,618. A seasonal directional bet explains part of the results. [Paired comparisons](results/paired.csv) · [Daily live results](results/live_daily.csv)

## What each input changes

- **Gas, coal and carbon price the auction.** Across three discovery windows, adding the three quotes lowered clearing-price mean absolute error from €16.40, €24.29 and €25.39/MWh to €8.65, €6.39 and €8.00/MWh. Gas and carbon alone captured most of this gain. Their daily correlations with the settlement spread were near zero. Neither of two illustrative efficiency assumptions produced a gas–coal cost crossover in the 474 discovery days. Fuel efficiency and the cost of emissions provide a physical explanation for changes in dispatch order. The estimated values here come from the simulated market. [Commodity study](commodity.md) · [IEA on the power-sector merit order](https://www.iea.org/reports/implementing-effective-emissions-trading-systems/ets-in-power-sector)
- **Forecast revisions inform the side of the trade.** In comparable calendar and forecast net-load groups, the upper versus lower quartiles of the latest solar revision differed by 637 MW and by −€15.92/MWh in realised spread. The corresponding wind contrast was 1,154 MW and −€11.28/MWh. Settlement moved farther than clearing. Wind provider disagreement was informative about forecast error but weak for trading direction. The weather observations here are the synthetic game's published forecasts and released generation. [Weather and revision study](weather.md)
- **Demand and outages improve entry estimates.** Adding load and announced thermal capacity to calendar and renewables reduced average clearing-price error from €22.10 to €17.38/MWh. Large nuclear outages sometimes coincided with profitable buys. The advantage of using the outage to override a weak trade signal had an interval spanning zero. Announced headroom also tracked the clearing-price regime, making a separate scarcity premium hard to identify. [Demand, headroom and outage study](capacity.md)
- **Quarter-hour volatility gives limited directional information.** In 356 held-out extreme-spread hours within discovery, all four quarter spreads had the same sign. Removing the single largest quarter preserved the hourly sign in every case. Within-hour net-load variation predicted quarter-price dispersion more reliably than hourly absolute spread. [Quarter-hour settlement study](settlement.md)
- **Liquidity determines how much of a forecast earns money.** Aggressive 20, 60 and 180 MW historical orders moved clearing adversely by about €0.18, €0.53 and €1.58/MWh on average. At 180 MW the 99th percentile was about €18/MWh. Clearing on a buyer's price step exposed large orders to particularly high costs. In the March 6–15 live subset, removing the incumbent changed 33 of 240 clearing prices beyond rounding. [Auction study](auction.md) · [Participant study](participants.md)

These findings motivated three different implementations. The **conditional** model predicts a distribution of auction prices and estimates the settlement spread at each of 31 hypothetical clearing prices. It chooses a buy threshold, a sell threshold or withdrawal on either side, with a €3/MWh expected fill hurdle. The **revision** model estimates direction from forecast updates and uses paired historical forecast errors to choose its limits. The **analog** model prices both sides using 180 similar historical hours and reduces volume where estimated profit is small. [Conditional design](conditional_model.md) · [Revision design](revision_model.md) · [Analog design](analog_model.md)

### Can a feature improve price forecasts and hurt the book?

Yes. A separate researcher masked each feature family in training and prediction, refit the otherwise identical conditional candidate, and scored the resulting books on validation. Removing all three commodity quotes increased P&L by €182,260. A single follow-up tested that exact change on both comparison windows. It added €52,324 in the historical holdout but lost €27,989 against the full model in the live replay. Removing both wind levels and wind revisions cost €118,757 on validation, with a wide interval. Wind contributes to both the forecasts and derived net load. These are changes to the whole decision rule, and the individual contributions cannot be added together. The primary models and their ranking were frozen before this secondary analysis. [Factor ablations](ablation.md) · [Follow-up design](results/followup_design.md) · [Follow-up results](results/commodity_followup.csv)

## Exposure, adverse settlement and the incumbent

At 20 MW, the 80-day live-curve replay gave analog €13.60 per filled MWh and a €26,763 peak-to-trough drawdown. Revision earned €11.28/MWh with a €57,244 drawdown. Conditional earned €11.09/MWh with a €45,166 drawdown. Conditional filled 33,001 MWh against 18,166 MWh actually filled by the incumbent, which earned €5.56/MWh. Dropping the conditional model's five best days left €194,422. On March 6–15, it earned €23,251 against the incumbent's actual €27,178. These comparisons span multiple incumbent versions. [Risk and exposure](results/risk.csv) · [Participant evidence](participants.md)

The following stress moves settlement against each net position. It is a sensitivity in EUR per filled MWh. The organizer does not publish a settlement-impact function. Only 20 MW was available in these live rounds. The larger caps are hypothetical phase scenarios holding all other players' books fixed. [Competition rules](../../task/README.md) · [Stress calculations](results/risk.csv)

| Conditional model on 80 live days | 20 MW | 60 MW | 180 MW |
|---|---:|---:|---:|
| Recorded settlement | €366,051 | €1,062,623 | €2,891,588 |
| €5/MWh adverse settlement | €201,046 | €569,806 | €1,430,071 |
| €10/MWh adverse settlement | €36,041 | €76,989 | −€31,446 |
| Break-even adverse movement | €11.09/MWh | €10.78/MWh | €9.89/MWh |

## Prospective check

Each of the three Astra agents' paper books was saved for March 27, 28 and 29, 2025 before the server deadline. The confirmed margins were 25.2, 49.2 and 49.0 seconds. Receipts include the round, constraints, server timestamps and hash of the saved book. After all 24 hourly products were released for each day, the saved books were scored against that day's actual curves. All three candidates lost to the incumbent on the three-day aggregate. On March 27 alone, conditional lost €16,413 while the incumbent earned €13,615. On March 29 all three candidates made money. The prospective sample gives a direct reason to keep the models in shadow. [Receipts, books and released marks](results/forward/) · [Daily comparison](results/forward/daily.csv)

## Timing and reproducibility

Seven GPT-6.2 Sol researchers covered commodity economics, weather revisions, capacity and demand, quarter-hour settlement, auction microstructure, participant effects and the later factor ablation. Three GPT-6.2 Astra researchers independently built the original candidates from the new findings. Discovery used raw organizer inputs for January 1, 2023 through April 18, 2024. Validation ran April 19 through September 30. The historical holdout ran October 1 through December 30. January 1 through March 21, 2025 supplied the 80 released competition days. The partial archive boundary day was excluded from scoring. Original hypotheses and selection rules are recorded in the [protocol](protocol.md).

Each fit used archive outcomes available through D−2 at the start of its evaluation period. Live model weights were held fixed. Forecast vintages were matched by provider, technology and delivery time; quotes were restricted by maturity and gate publication time. Conditional also used recent observed forecast errors from products ending by gate. Current-round realised variables and curves entered scoring after book generation. The replay removed the incumbent's submitted book from the live curves, inserted the candidate, recomputed price and partial fills, and gave existing equal-price orders priority. Settlement and competitors' orders were held fixed. The price-only replay is available in the daily CSVs under `marks`. [Gate timing](../../task/data-and-timing.md) · [Replay implementation](compare.py)

All 6,144 historical comparison hours reproduced their zero-team clearing price exactly. All 1,920 retrospective and 72 prospective live hours reproduced published clearing within €0.00005/MWh. Removing and reinserting the incumbent reproduced its 80-day aggregate official order P&L within €0.07. That checks the auction reconstruction; the alternative settlement remains unobservable. During implementation a timestamp-unit normalization was added after the source hash was first taken. The original source was restored. All saved limits and sizes were reproduced exactly across validation, holdout, released live and the three forward days using nanosecond UTC indexes. The saved forward gate features were reconstructed and checked against the predeadline books. [Model hashes](results/frozen_models.sha256) · [Organizer auction definition](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

Run the following from the repository root with its locked environment and organizer historical archive installed. These comparison commands read the captured live data locally. The separate feed and paper-book capture scripts use read-only game methods. The study has no order writer.

```sh
.venv/bin/python research/fresh_market_20261128/compare.py validation
.venv/bin/python research/fresh_market_20261128/compare.py holdout
.venv/bin/python research/fresh_market_20261128/compare.py live
.venv/bin/python research/fresh_market_20261128/risk.py
.venv/bin/python research/fresh_market_20261128/figure.py
.venv/bin/python research/fresh_market_20261128/commodity_followup.py
```
