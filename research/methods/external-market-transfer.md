# Can a Czech-derived spread signal beat simple policies in Slovakia?

**The hybrid led all seven baselines on the Slovak dates it could score, and the test fell short of the frozen decision criteria.** At €2/MWh, it earned **€14,137.37** versus **€9,457.11** for the strongest baseline, the hour-neutral auction-shape rule. The signed difference was **+€4,680.26 (+49.5%)**, with 7 of 7 competitors beaten (100%) and zero ties. Its €2.89 net per MWh exceeded the comparator's €1.87. The paired interval for average daily advantage included zero (**−€13.72 to +€85.05/day**, observed +€22.18/day). The hybrid beat this comparator in five of ten months, and only **211 of 302** ordinary days had all required observations. In the unchanged November replication, the hybrid trailed the four-week mean by €330.17 (11.5%). All trading strategies lost money at €10/MWh in both tests. [Frozen calculation and source retrieval](replay_external_spreads.py)

## Holdout cash and coverage

| Rule | MWh at €2 hurdle | Net at €2 | Net €/MWh at €2 | Drawdown at €2 | Same trades, net at €10 | €10 hurdle and cost net |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid | 4,898 | 14,137.37 | 2.89 | 1,560.05 | −25,046.63 | −4,515.31 |
| Same-slot four-week mean | 4,944 | 4,697.17 | 0.95 | 5,300.85 | −34,854.83 | −18,549.90 |
| Same-slot four-week median | 4,703 | 7,511.63 | 1.60 | 1,951.06 | −30,112.37 | −5,368.88 |
| Same slot last week | 4,954 | −5,541.75 | −1.12 | 7,366.79 | −45,173.75 | −40,714.44 |
| Daily-neutral spread pairs | 4,474 | 6,226.27 | 1.39 | 2,648.12 | −29,565.73 | −4,440.76 |
| Hour-neutral spread pairs | 2,190 | 2,861.42 | 1.31 | 363.72 | −14,658.58 | −41.96 |
| Hour-neutral auction-shape pairs | 5,064 | 9,457.11 | 1.87 | 1,216.11 | −31,054.89 | −25,577.13 |
| No trade | 0 | 0.00 | — | 0.00 | 0.00 | 0.00 |

The hybrid’s cumulative advantage was concentrated in January and October. These months contributed +€7,347.58 versus the auction-shape comparator. The other eight months together contributed −€2,667.32. Even with the higher €10 hurdle, the hybrid lost €4,515.31 on 1,571 MWh. Its worst daily net at the €2 cost was −€790.36 versus −€595.12 for the leading baseline. Amounts assume full acceptance and close at the retrospectively published native index.

| Month | Ordinary days | Both marks complete | Scored days | Hybrid net at €2 | Auction-shape net at €2 |
|---|---:|---:|---:|---:|---:|
| Jan | 31 | 31 | 31 | 5,124.77 | 1,635.26 |
| Feb | 28 | 27 | 26 | 1,120.89 | −1,082.40 |
| Mar | 30 | 22 | 18 | −113.65 | 2,173.35 |
| Apr | 30 | 25 | 18 | −87.88 | 616.92 |
| May | 31 | 26 | 20 | −382.16 | 820.51 |
| Jun | 30 | 29 | 28 | 1,349.91 | 445.49 |
| Jul | 31 | 26 | 23 | 425.76 | 1,847.50 |
| Aug | 31 | 24 | 20 | 720.15 | 1,222.17 |
| Sep | 30 | 21 | 5 | 683.17 | 339.97 |
| Oct | 30 | 26 | 22 | 5,296.41 | 1,438.34 |
| **Total** | **302** | **257** | **211** | **14,137.37** | **9,457.11** |

The raw extracts each contained 29,184 rows and all delivery durations were 15 minutes. Both markets returned 92 quarters on 29 March and 100 on 25 October. All day-ahead prices were final and present. The 140 native intraday null price rows all had zero or missing traded volume. All three €0/MWh intraday marks had positive traded volume and remained valid observations. Complete matched coverage was 85.1%. The stricter common history mask left 69.9%, including just five September days. This coverage makes the reported performance conditional on active, observable quarters and the required rolling histories. The experiment does not support a decision to trade the hybrid on the full window. The hybrid beat the comparator on 106 individual days and lost on 105, with zero ties. The weekly benchmark lacked its lag on 36 otherwise matched days. The hybrid lacked sufficient prior data on 21, with some overlap.

As an ex-post check on the Czech mechanism, the native Slovak intraday residual's RMS was **97%** of the day-ahead residual's RMS on the scored dates. The intraday-on-day-ahead residual slope was **0.670**. The earlier Czech study found a 42–49% residual RMS ratio on OTE's combined mark. The two analyses cover different periods, bidding zones and price constructions. They cannot isolate a product-mix effect.

## Holdout protocol · 28 November 2026

Use the Slovak bidding zone as the external test, with delivery dates **1 January–31 October 2026** and local clock time. The only Slovak prices inspected before setting these rules were 15–16 December 2025, to check format. Build rolling inputs from delivery dates from 1 October 2025 forward. Do not look at Slovak holdout prices, structural diagnostics or scores until the strategy and scoring code are frozen. Czech observations in [[czech-spread-attribution]] and [[czech-adaptive-strategies]] informed this experiment. The test is a previously unscored market and exit mark. European market coupling makes it a geographically held-out sample with possible shared price shocks.

Use only native 15-minute product prices, in EUR/MWh. Day-ahead is OKTE's final Slovak price, field `price` of `/api/v1/dam/results`. Intraday is `Weighted average price of all trades (EUR/MWh)` in `15 min.csv` from the public intraday detailed export. The latter excludes the separate 60-minute report. Use the same delivery day and 15-minute period number on both legs. Drop clock-change days and report all coverage gaps. If a native price is missing anywhere in a day, exclude the day from every score and from intraday signals. Require at least 85% of ordinary delivery days in the test and at least 70% in each month for a decision. [OKTE day-ahead overview](https://www.okte.sk/en/short-term-market/published-information-of-dam/day-ahead-detailed-overview/) · [OKTE intraday export](https://www.okte.sk/en/short-term-market/published-information-of-idm/intraday-detailed-overview/)

### Signal and positions locked before reading holdout outcomes

At the D−1 day-ahead gate, use complete observations through D−2. In the trailing 28 calendar days, require 20 observations. Forecast the spread, intraday minus day-ahead, from three terms.

1. **Common daily premium.** Take half the median of the most recent seven calendar days of observed daily mean spread, requiring four days. Cap the result between −€5 and +€5/MWh to limit how many positions can change together.
2. **Hour relative to the day.** For each clock hour, use the trailing median of its observed average spread minus its day's mean spread.
3. **Quarter relative to the hour.** Average two forecasts with equal weight. The first is the trailing slot mean of the observed spread minus its hourly mean. The second is the trailing mean day-ahead residual for the slot, multiplied by beta minus one. Beta is the pooled least-squares slope of observed within-hour intraday residual on day-ahead residual through zero, fitted using the same history and clipped to [0, 1]. Set beta to 1 if the historical residual variance is zero.

Trade 1 MWh per selected quarter (4 MW), with at most 24 MWh gross and 16 MWh on either side per delivery day. Eligible positions strictly exceed the hurdle in absolute forecast spread. Fill slots in decreasing absolute predicted spread, breaking ties by earlier delivery. Reuse the same allocation for unrestricted baseline forecasts. Apply identical full fill and settlement at the native index for all policies. This estimates index cash and assumes a trader can enter and exit the resulting positions. It supplies no bid-depth, fill, collateral or price impact evidence.

Prespecified competitors are no trade, same-slot four-week mean, same-slot four-week median, last week's same slot, daily-neutral pairs using the mean (up to 12 on both sides), strongest buy/sell in each hour on the slow historical spread signal, and the same hour-neutral rule on negative trailing day-ahead shape alone. If more than 12 hours qualify for the hour-neutral rules, keep the hours with greatest predicted difference between their two quarters. Most-recent complete day-ahead and intraday input limits apply to all strategies. The exact common eligible sample also requires the weekly spread to be available. Report both coverage of raw matched marks and final scored dates.

### Decision locked before reading holdout outcomes

Primary score is horizon-wide net cash at a €2/MWh hurdle and all-in round-trip cost. The hybrid clears the decision bar only if its net is at least 15% higher than the strongest prespecified baseline, with positive absolute net, at least 5% more net per MWh than that same comparator, and wins against that comparator in at least six of the ten months. The paired moving-block central 95% interval for daily net cash advantage over that comparator must exclude zero on the positive side. Report the interval as descriptive because the comparator is the strongest observed baseline. Use blocks of seven consecutive calendar days drawn with replacement, no block crossing omitted days, 10,000 draws, seed 17. Also report drawdown, turnover, cash by month, all fixed comparisons and €10 stress on unchanged trades and under a corresponding entry hurdle. A failed bar leaves this one holdout spent for iterative tuning.

## Acquisition after the freeze

The protocol and scorer were committed as `aebc2c0` before holdout retrieval. The monthly intraday CSV export timed out. The replay uses the equivalent official JSON route `/api/v1/idm/results?productType=15` in five-day batches, taking `priceWeightedAverage`. The two formats agreed on all 192 native quarter prices from 15–16 December 2025, the format sample. The JSON route, equivalent field name and batch size were resolved after the freeze. The candidate, benchmarks, costs, position constraints and decision rule stayed as written. Each downloaded response is cached and hashed in the script output. For the original 93 payloads, the SHA-256 digest of the sorted lines `filename SHA-256` is `cc481387e11d0017ca8cfa4a9709c8b3998c529d7003b4a9c0a067c187eae6e6`.

```sh
python3 research/methods/replay_external_spreads.py /tmp/sfh-slovakia-holdout
```

For a single delivery day, the matching source requests are below. The replay expands them to the fixed warm-up and test ranges.

```sh
curl -fsS 'https://isot.okte.sk/api/v1/dam/results?deliveryDayFrom=2026-01-01&deliveryDayTo=2026-01-01'
curl -fsS 'https://isot.okte.sk/api/v1/idm/results?deliveryDayFrom=2026-01-01&deliveryDayTo=2026-01-01&productType=15'
```

## November replication locked before retrieving Slovak native November prices

Score **1–27 November 2026** as a separate replication after seeing the January–October outcome. Keep the hybrid, each control, all constraints, entry hurdles, fees, tie-breaking, data sources and eligibility rules fixed. Retain the October and earlier history so each day's estimate can update from completed marks through D−2. Report all signed scores and cash differences, coverage, whether the hybrid leads both on cash and efficiency, and both €10 stress cases. Report the frozen seven-day block interval if the observed dates supply contiguous weeks and state how many eligible blocks exist. Reuse the original 85% overall and 70% month coverage conditions. The original ten-month persistence criterion applies to the first test only. The short replication has no replacement persistence test and cannot retroactively satisfy the first test's criteria.

```sh
python3 research/methods/replay_external_spreads.py /tmp/sfh-slovakia-holdout --november-replication
```

### Replication outcome

The four-week mean led the November replication at **€2,874.87** net. The hybrid earned **€2,544.70**, a signed difference of **−€330.17 (−11.5%)**, and had lower net cash per MWh. It beat six of seven competitors (85.7%) with zero ties. Against the mean it earned more on 11 days and less on 12, with zero ties. Its average daily difference was **−€14.36** and the seven-day-block 95% interval was **−€31.45 to +€17.15/day**. Only three overlapping contiguous seven-day blocks were available, so the interval describes a small fraction of possible market conditions.

| Rule | MWh at €2 hurdle | Net at €2 | Net €/MWh at €2 | Drawdown at €2 | Same trades, net at €10 | €10 hurdle and cost net |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid | 552 | 2,544.70 | 4.61 | 971.99 | −1,871.30 | −674.38 |
| Same-slot four-week mean | 533 | 2,874.87 | 5.39 | 371.50 | −1,389.13 | −12.04 |
| Same-slot four-week median | 530 | 2,471.70 | 4.66 | 255.09 | −1,768.30 | −939.90 |
| Same slot last week | 530 | 2,301.01 | 4.34 | 588.58 | −1,938.99 | −1,842.43 |
| Daily-neutral spread pairs | 454 | 2,033.00 | 4.48 | 306.32 | −1,599.00 | −1,068.10 |
| Hour-neutral spread pairs | 174 | 455.07 | 2.62 | 193.32 | −936.93 | −192.42 |
| Hour-neutral auction-shape pairs | 552 | 1,138.83 | 2.06 | 247.67 | −3,277.17 | −3,267.50 |
| No trade | 0 | 0.00 | — | 0.00 | 0.00 | 0.00 |

Each raw extract had 2,592 rows with aligned delivery timestamps. A null intraday mark on 11 November left 26 matched days. The common mask also omitted 1, 7 and 18 November because the weekly rule lacked a complete lag. The resulting **23 of 27 days (85.2%)** passed both coverage thresholds. The higher hurdle cut hybrid turnover to 371 MWh and still left a loss at €10. The replication used 99 API payloads including the original warm-up. Their sorted manifest digest, computed as for the first test, is `5e511b531f985e01c6da4c6f59f0da3c5eda82050361cc0fddea19e84a5791d5`.
