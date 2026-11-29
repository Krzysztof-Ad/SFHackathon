# Quarter-hour settlement and conditional fills

The largest hourly spreads persist across all four quarters. Forecast net-load ramps help predict how far apart quarter prices will be, with little improvement in hourly spread forecasts. Restrictive limits improved the historical results of a simple direction model in some periods, and the best cushion changed across periods.

## Source and timing

Organizer v0.4.9 history only, using monthly `prices_15m`, `prices_hourly`, `base_truth_15m`, and `outlook_15m` tables from January 1, 2023 through April 18, 2024 inclusive. All 11,376 UTC hours had a clearing price and four quarter settlements. The largest discrepancy between the published hourly settlement and the four-quarter arithmetic mean was 5.68e-14 EUR/MWh. [Competition settlement and timing](../../task/README.md)

Expanding training sets start in January 2023 and exclude the entire delivery day immediately before each holdout starts, so every training outcome could have been released by the first holdout gate. Models and thresholds are fixed within each holdout. Gate forecasts come from the organizer’s quarter-hour outlook. Same-hour lagged inputs use D−2, whose hours have ended before the D−1 noon UTC gate. Settlement and clearing for the target hour serve as labels and fill outcomes.

## Hourly spread tails persist across quarters

For each hour, subtract the hourly auction clearing price from each quarter settlement price. Define a tail using the training 95th percentile of absolute hourly spread, then apply that cutoff to held-out hours. To test whether one quarter drives the signal, remove the quarter with the largest absolute spread and recalculate the sign using the other three.

| Holdout | Hours | Mean spread, EUR/MWh | Tail cutoff, EUR/MWh | Tail hours | Share of absolute spread in tail | Median dominant-quarter share of gross absolute quarter spreads, tail / all | Sign lost or flipped, tail / all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Jul–Sep 2023 | 2,208 | +4.25 | 100.91 | 68 | 12.2% | 30.2% / 33.9% | 0% / 11.0% |
| Oct–Dec 2023 | 2,208 | +0.82 | 97.21 | 114 | 16.7% | 31.2% / 34.1% | 0% / 8.8% |
| Jan–Apr 18, 2024 | 2,616 | −3.54 | 97.19 | 174 | 20.6% | 29.8% / 35.0% | 0% / 10.6% |

All 356 tail hours had same-side quarter spreads. The median quarter price range in the tails was 63, 64 and 53 EUR/MWh across the three windows, versus 37, 39 and 42 overall. The tails can be volatile within the hour while remaining far from clearing throughout it. The shared hourly clearing price can move all four spread signs together, so this evidence cannot identify settlement curvature, the effect of a quarter-level physical imbalance, or the effect of live net team volume.

## Gate forecasts and persistence

Use the mean of available load, solar and wind providers by quarter, and define forecast net load as load minus wind and solar. In hours above the training 90th percentile of within-hour forecast net-load range, the realised quarter price range had a median of 63, 63 and 66 EUR/MWh across the three windows, versus 35, 35 and 39 in the remaining hours. After subtracting holdout means within UTC hour × month groups, forecast net-load range correlated with realised quarter price range at +0.38, +0.35 and +0.40. Correlations with absolute hourly spread were +0.08, +0.05 and +0.04. This adjustment is descriptive and uses holdout outcomes only to report correlations.

The base ridge model includes UTC hour, month, weekend, and mean load, solar and wind forecasts. Adding forecast net-load range and the signed last-minus-first quarter ramp improved quarterly price range MAE from 19.90 / 22.56 / 23.07 to 18.95 / 21.31 / 21.14 EUR/MWh. Mean absolute hourly spread forecast error barely changed, from 33.80 / 37.20 / 40.67 to 33.82 / 37.19 / 40.63 EUR/MWh. These two range and ramp transforms describe local variation in the gate forecast. Their coefficients do not identify a nonlinear pricing mechanism.

D−2 clearing price carried moderate same-hour persistence (correlations +0.36/+0.37/+0.35). Spread persistence was weak (−0.02/+0.08/+0.01). D−2 wind, solar and load forecast errors each had absolute correlations below 0.10 with the hourly spread, and adding the errors jointly to the base model barely changed held-out spread MAE. Adding D−2 clearing, spread and quarter price range jointly increased spread MAE in all three periods. The 06–11 UTC block mean spread fell from +11.1 to +6.3 to −0.8 EUR/MWh. January averaged +7.0 and April 1–18 averaged −13.6 EUR/MWh in 2024. Weekend-minus-weekday means were +0.8, +8.0 and −1.6 EUR/MWh. Calendar effects may combine weather, fuel and regime differences. There are too few repeated seasons to assign these differences to the calendar itself.

## Conditional limits and defensive stress

Use the sign of the base spread prediction as the side. Fit a separate clearing price regression on base features plus D−2 clearing price, spread and quarter price range. The limit is predicted clearing plus side × cushion. In the price-taking replay, a buy fills at historical clearing strictly below its limit, and a sell strictly above. A fill earns the side-signed spread for 1 MWh. Prices exactly at the limit earn zero in the replay. The same direction applied to every hour with a hypothetical guaranteed fill is the full-fill comparison. Training-95th tail clipping caps both gains and losses at the absolute spread cutoff. The independent stress subtracts €5 on every filled MWh to show sensitivity to adverse execution or settlement.

| Cushion, EUR/MWh | Jul–Sep P&L / fill | Oct–Dec P&L / fill | Jan–Apr 18 P&L / fill |
| --- | ---: | ---: | ---: |
| −20 | +0.19 / 1.4% | +2.13 / 9.4% | +1.09 / 15.7% |
| 0 | +1.30 / 14.2% | +6.18 / 45.2% | +1.97 / 32.4% |
| +20 | +0.89 / 55.6% | +8.04 / 85.9% | +4.72 / 58.3% |
| +40 | −0.77 / 90.4% | +6.11 / 97.0% | +7.99 / 87.2% |
| Full fill | −2.31 / 100% | +6.10 / 100% | +6.95 / 100% |

P&L is EUR per candidate hour, with no-fill hours included. At zero cushion, tail-clipped P&L was +1.26/+5.86/+1.97 and €5 stress P&L was +0.59/+3.92/+0.35 per candidate hour. The strategy lost money on 26%/36%/28% of all delivery days. Worst days lost €332/€819/€1,235 in the 1 MWh-per-fill replay. In the first holdout the +20 cushion turned negative under the €5 stress (−€1.89 per candidate hour).

The clearing forecast bias was +18.84/+5.75/+22.83 EUR/MWh, and just 3.5%/40.0%/28.8% of candidates were buys. The zero cushion pools materially different effective thresholds and directions across windows. Always-buy full-fill P&L was +4.25/+0.82/−3.54 per hour, and always-sell took the opposite result. The calendar-only directional baseline returned −0.82/+3.23/+7.24. Adding ramp features to the base directional model returned −2.47/+6.20/+7.51, or −2.45/+6.50/+6.46 under symmetric clipping. Fit quality and directional P&L answer different questions.

Live fills can be partial, can move auction clearing, and can affect settlement. These runs give exploratory evidence that the limit and its calibration matter. No cushion emerged as a stable optimum across windows, and the replay supplies no MW sizing evidence.

## Reproduce

From the repository root, pass the unpacked organizer history directory to [settlement.py](settlement.py).

```sh
uv run --no-sync python research/fresh_market_20261128/settlement.py ~/.cache/sfhackathon/history/*
```
