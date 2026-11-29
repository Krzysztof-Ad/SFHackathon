# Gas, coal and carbon at the auction gate

Raw organizer fuel and carbon quotes substantially improved zero-team day-ahead clearing price forecasts across three chronological discovery windows. Their incremental value for settlement spread was uncertain. The data cover a persistent modeled gas-over-coal cost advantage under two illustrative sets of efficiency assumptions, so they offer no examples of a modeled switch between cheaper fuels.

## Data and gate alignment

- Source is the organizer's raw historical Parquet `commodity_quotes` and `prices_hourly` with manifest format version 1, interpreted using the [v0.4.9 historical and live field definitions](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#commodity-quote-rows).
- Discovery includes **2023-01-01 through 2024-04-18** inclusive, 474 UTC delivery days and 11,376 hours. The manifest describes 731 calendar delivery days through 2024-12-31, with the final day unfinished at its 12:00 UTC release cutoff. Taking the floor of 65% of 730 complete calendar days gives 474, earlier than the July 1 ceiling. No tail outcomes were evaluated. All 11,376 discovery hours had both power prices and the spread.
- For each gate, select the latest quote at or before `gate_utc` with `delivery_date` equal to the UTC delivery day, separately for each commodity. Every discovered day had all three exact maturities from 00:00 UTC on D−1, 12 hours before its gate. No maturity interpolation, carry-forward or alternate tenor was required. In a live feed, ascertain that exact maturity is present and keep a missing value if absent.
- Outcomes are hourly zero-team auction clearing and settlement, with the spread defined as settlement minus auction clearing. Only gate-known outlook values and quotes enter predictors. Same-day market results are labels. Actual competition fills may move clearing and settlement. [Organizer game description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market)

## Co-movement and modeled switching

| Daily Pearson correlation | Auction price | Settlement price | Settlement spread |
| --- | ---: | ---: | ---: |
| Gas level | 0.56 | 0.35 | −0.02 |
| Coal level | 0.32 | 0.23 | +0.03 |
| Carbon level | 0.58 | 0.38 | ≈0.00 |
| Gas daily change | 0.08 | 0.03 | −0.02 |
| Coal daily change | −0.02 | 0.03 | +0.05 |
| Carbon daily change | 0.14 | 0.11 | +0.03 |

Gas and coal levels correlate at 0.58, gas and carbon at 0.73, and coal and carbon at 0.42. Daily change correlations are 0.45, 0.29 and 0.16 respectively. The weaker correlations for changes make trends and shared regimes plausible explanations for part of the relationship in levels. A day contributes once to these correlations.

For an illustrative generator, use `(fuel EUR/MWh_th + emissions t/MWh_th × carbon EUR/t) / efficiency` in EUR/MWh electric. Hold emissions coefficients at 0.202 for gas and 0.341 for coal and compare efficiencies of 55%/38% or 50%/42%. These are assumptions for sensitivity analysis. The organizer identifies commodity prices as a driver of thermal offers and does not supply unit-specific coefficients in the quote schema. [Organizer market description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market)

- Raw median quotes were gas €19.39/MWh thermal, coal €59.84/MWh thermal and carbon €144.92/t.
- With 55%/38%, median modeled gas and coal costs were €89.05 and €290.15/MWh. The gas-minus-coal gap ranged from −€248.80 to −€163.12/MWh and had a median of −€196.51/MWh. With 50%/42%, it ranged from −€201.35 to −€130.82/MWh and had a median of −€159.61/MWh. Gas was cheaper every day under both assumptions. These proxies omit unit-specific costs and operating limits. A cheaper fleet may still lack the capacity to meet residual load.
- In the lowest third of expected hourly residual load, mean spreads across the three ascending gas-minus-coal gap thirds were −€2.91, −€6.45 and −€11.34/MWh. At medium load they were −€3.19, +€3.83 and −€3.50, and at high load +€3.20, +€6.17 and −€1.79. There were 1,112–1,402 hours per cell. Residual load is median-provider demand less median-provider wind and solar. Thresholds come from the entire discovery sample and these cells describe that sample. They do not isolate fuel effects or validate a live switch rule.

## Chronological forecasts

Fit the same histogram gradient boosting configuration separately for each outcome and feature set. The gate baseline includes UTC hour, annual cyclic terms, weekend, load, wind, solar, announced thermal capacity, residual load and the max-minus-min of each technology's four providers. Compare adding raw gas, coal and carbon to adding modeled gas cost, coal cost and their difference. Forecast with models frozen at the start of each window and trained only through D−2 relative to that first delivery day. The three test windows contain 92, 60 and 49 days. Hyperparameters are fixed across fits.

| Window | Feature set | Clearing MAE | Settlement MAE | Spread MAE | All-fill EUR/hour per 1 MW |
| --- | --- | ---: | ---: | ---: | ---: |
| Oct–Dec 2023 | Baseline | 16.40 | 40.29 | 39.20 | 2.95 |
| | Raw quotes | 8.65 | 43.23 | 39.82 | 5.16 |
| | Modeled costs | 9.60 | 40.82 | 38.71 | 5.33 |
| Jan–Feb 2024 | Baseline | 24.29 | 44.47 | 41.49 | 3.87 |
| | Raw quotes | 6.39 | 42.15 | 41.30 | 5.49 |
| | Modeled costs | 7.55 | 41.75 | 40.90 | 3.50 |
| Mar–Apr 18 2024 | Baseline | 25.39 | 48.41 | 43.99 | 8.66 |
| | Raw quotes | 8.00 | 44.50 | 43.34 | 10.90 |
| | Modeled costs | 8.03 | 46.26 | 45.48 | 9.14 |

All MAEs are in EUR/MWh. The all-fill proxy buys 1 MW on a positive forecast and sells 1 MW on a negative forecast for one hour, assuming every bid fills at the zero-team clearing price. Paired raw-minus-baseline spread MAE was **+€0.07/MWh** with an empirical 95% 7-day moving-block interval **[−€1.65, +€1.79]**. The all-fill score delta was **+€2.04/hour per 1 MW** with interval **[−€1.01, +€5.40]**. For modeled costs those deltas were **−€0.03/MWh** **[−€1.88, +€1.60]** and **+€1.10/hour per 1 MW** **[−€3.85, +€6.33]**. Resampling retains all hours in each delivery day and uses 5,000 draws. The intervals describe the fixed models on these discovery windows and do not cover model selection, alternate fit dates or a change in the market regime.

## Clearing-price calibration and fill selection

| Clearing MAE, EUR/MWh | Oct–Dec | Jan–Feb | Mar–Apr 18 |
| --- | ---: | ---: | ---: |
| Gas alone added to baseline | 14.32 | 9.62 | 9.04 |
| Carbon alone added | 14.41 | 8.34 | 7.84 |
| Gas and carbon added | 9.14 | 6.38 | 7.66 |
| Gas, coal and carbon added | 8.65 | 6.39 | 8.00 |

Most clearing-price gains also appeared with gas and carbon alone. With all three quotes, the fraction of forecasts within €10/MWh of clearing was 71%, 84% and 74%, versus 30%, 14% and 14% with the gate baseline. Raw-quote residuals (actual minus forecast) had 10th to 90th percentile intervals of [−€16.73, +€6.31], [−€6.94, +€11.01] and [−€8.14, +€16.65] per MWh. The changing bias and asymmetry matter for a one-sided limit.

To isolate the effect of the price forecast, keep the baseline spread model's side and compare two prices for a 1 MW order. Bids equal forecast clearing plus €10/MWh for buys and minus €10/MWh for sells. Fill only when the limit strictly crosses the observed zero-team clearing price, then use the observed spread for P&L. Count unfilled hours as zero. The script also prints fixed cushions of €0, €5 and €20 and varies the direction model.

| Window | Baseline price fill rate | Raw-quote price fill rate | Baseline price EUR/hour | Raw-quote price EUR/hour |
| --- | ---: | ---: | ---: | ---: |
| Oct–Dec 2023 | 62% | 84% | 4.54 | 2.86 |
| Jan–Feb 2024 | 47% | 91% | 3.02 | 4.93 |
| Mar–Apr 18 2024 | 36% | 89% | 1.33 | 9.59 |

The additional fills had different payoffs across windows. This exercise ignores market impact, competing team orders and partial fills, so it measures price selection in the zero-team baseline. It does not establish a cushion to use for live orders. Fuel quotes merit an independent clearing-price feature test, with spread-side rules evaluated on their own incremental P&L under comparable fill assumptions.

## Reproduction

From the repository root run `OMP_NUM_THREADS=4 .venv/bin/python research/fresh_market_20261128/commodity.py`. The [script](commodity.py) defaults to the newest extracted manifest directory under the organizer cache and accepts an explicit directory as its first argument. It uses the existing pandas, NumPy, PyArrow and scikit-learn installation. The data cutoff is fixed in the script. No network calls or order submissions are needed.
