# Does a day-ahead limit improve the Czech auction score?

The simple policy that priced limits using the unconditional intraday mean had the highest €2/MWh score of the three policies in all three historical windows. Its primary January–July result was **€6,982 on 10,573 accepted MWh**, or €0.66 net per accepted MWh. It lost €5,140 on its worst day. Preserving the historical dependence between auction and intraday prices in bid selection produced **−€2,309**. Neither policy qualified as profitable at €10/MWh in any window. [Replay code](replay_limit_bids.py)

## Realized scores

January–July was newly scored for this experiment. August–October and November had already been studied with other policies. All are retrospective windows. Each comparison uses the same eligible delivery quarters for all three policies. The fill rate uses submitted orders as its denominator. Each filled order represents 1 MWh.

| 2026 window | Policy | No bid | Submitted | Filled | Fill rate | Net at €2 | Net at €10 |
|---|---|---:|---:|---:|---:|---:|---:|
| Jan–Jul · 208 days | Market | 12,680 | 7,288 | 7,288 | 100% | −€22,910 | −€81,214 |
| | Joint | 1,292 | 18,676 | 9,323 | 49.9% | −€2,309 | −€76,893 |
| | Independent | 0 | 19,968 | 10,573 | 53.0% | €6,982 | −€77,602 |
| Aug–Oct · 89 days | Market | 3,288 | 5,256 | 5,256 | 100% | €5,861 | −€36,187 |
| | Joint | 264 | 8,280 | 4,739 | 57.2% | €19,857 | −€18,055 |
| | Independent | 0 | 8,544 | 3,918 | 45.9% | €20,611 | −€10,733 |
| Nov 2–25 · 24 days | Market | 932 | 1,372 | 1,372 | 100% | −€7,822 | −€18,798 |
| | Joint | 0 | 2,304 | 915 | 39.7% | −€402 | −€7,722 |
| | Independent | 0 | 2,304 | 610 | 26.5% | €183 | −€4,697 |

**Did fills select worse outcomes?** For each submitted order, take the realized ID-minus-DA spread with the sign of the submitted side, even when the order missed. In January–July, independent's filled orders averaged **+€2.66/MWh** gross and its rejected orders averaged **−€3.57/MWh** counterfactually. Joint scored **+€1.75 versus −€2.39**. Both policies selected more favorable spreads in aggregate, but joint's accepted spread fell short of the €2 fee. This diagnostic compares different quarters and directions. It cannot isolate the effect of moving a limit on an otherwise identical order. Only one accepted order equaled its limit across these runs, for independent in January–July. [Replay code](replay_limit_bids.py)

November's €183 amounted to €0.30 net per accepted MWh. The higher score of the independent policy establishes the historical ranking on this grid and lookback. It gives no basis for treating the two market prices as statistically independent. The earlier four-week exact-quarter market policy earned €43,576 in August–October, above every policy here. Its lookback, pooling and chosen orders differ, so that comparison combines forecasting and bid-selection effects. [Earlier spread comparison](czech-spread-model-comparison.md)

## What each policy knew

Before examining the scores, we fixed three policies, an 84-day lookback, three price quantiles and the scoring windows. At the simulated noon D−1 decision, each policy uses paired historical prices through D−2. It pools the four delivery quarters in the same local clock hour, using at most 336 price pairs. Within an hour it submits the same instruction for each eligible quarter. Candidate orders buy or sell 1 MWh with a limit at the 25th, 50th or 75th percentile of historical auction prices, rounded to euro cents. An unrestricted order in either direction and a zero-payoff skip are also available.

- **Market** chooses an unrestricted buy or sell from the historical average signed spread, or skips if neither side covers €2/MWh.
- **Joint** scores each side and limit against the historical DA/ID pairs. It divides net profit from accepted orders by *all* historical scenarios, giving rejected orders zero. It submits the highest positive expected-value order.
- **Independent** evaluates the same orders with the same historical DA prices and fill rule. It replaces every scenario's later ID price with the unconditional historical ID mean for the hour. This preserves both marginal means while removing dependence between the auction fill and the later mark. Realized scoring uses the actual paired prices for all three policies.

For a buy, the model accepts at a clearing price at or below the limit. For a sell it accepts at or above the limit. Every fill pays or receives the clearing price. A buy earns ID mark minus DA clearing price minus €2 and a sell earns DA minus ID minus €2. Unrestricted orders always fill. A rejected order or skipped quarter earns zero. Under the €10 stress, the bids and fills are identical and each fill costs an additional €8.

## Scope and reproduction

This is a price-taking, uniform-price counterfactual with full 1 MWh fills, including at equality. Actual marginal orders can fill partially. One MWh over a quarter represents 4 MW. The experiment ignores the bid's price impact, capacity, collateral, inventory and coupled or block orders. It assumes an automatic opposite settlement at OTE's published standard-contract intraday weighted average. That average aggregates trades across time and gives no evidence that a trader could obtain it for an offsetting order. The event's bid acceptance, payment and settlement rules remain open. [OTE auction and intraday fields](czech-spread-model-comparison.md) · [Czech matching-curve example](auction-curves-and-joint-scenarios.md)

Extract the English V0 markets/RRD workbooks from both archives. The replay shares the ordinary-day filters and eligible observations with the existing comparison, including lag availability, and uses all available historical price pairs inside each training window. The archives are retrospective snapshots. Availability and revisions at the historical gate have not been reconstructed. [2025 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)

Run from the repository root with the dependencies of the existing spread replay installed.

```sh
python3 research/methods/replay_limit_bids.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx
```
