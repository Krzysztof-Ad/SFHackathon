# Renewable forecasts, revisions and the settlement spread

The most useful gate-safe weather signal was the direction of revisions across the four providers. Larger upward revisions to wind or solar were followed by lower zero-team spreads. The relationship was strongest for solar at 10:00–14:59 UTC. A simple chronological model benefited from renewable revisions relative to its own latest-outlook baseline, with a larger and more consistent improvement when it also used load revisions. Calendar plus revisions for all three technologies was the strongest model for the all-hour full-fill proxy. The study found little directional benefit from provider identity or disagreement.

## Source and sample

Run `.venv/bin/python research/fresh_market_20261128/weather.py` from the repository root, optionally passing the extracted history directory. The inputs are the organizer's raw `forecasts` and `prices_hourly` Parquet, with coverage taken from `manifest.json`. The archive begins 2023-01-01 and its cutoff is 2024-12-31 at 12:00 UTC. The 65% boundary falls earlier than 2024-07-01 and leaves 474 complete days through 2024-04-18 inclusive, 11,376 hours. The other dates were reserved. The solar accuracy and main solar contrast sample uses latest ensemble mean ≥100 MW, 5,633 hours, to exclude solar's largely structural zeros. These are simulated fleet forecasts and available generation before dispatch or curtailment. The documented weather-related historical fields are solar and wind forecasts and installed capacity. [Organizer data reference](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#outlook-and-fundamentals)

The three runs were issued 17, 9 and 1 hours before the delivery day's 12:00 UTC D−1 gate. For each technology, provider and run, the hourly value averages its four quarter-hour quantities. The analysis found zero duplicate quarter-hour keys, zero missing or partial provider-run hours out of 409,536, and exact agreement between the reconstructed latest forecasts and the embedded hourly outlook. All study hours had both prices and the spread matched settlement minus auction price exactly. The historical labels describe the zero-team market. [Forecast timestamp rules](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#forecast-rows)

## Forecast quality and realised surprises

The latest run improves ensemble solar MAE by 10% and wind MAE by 15% from the oldest run. The ensemble beats each latest individual provider in MAE. Medians and means produce similar MAE. The individual solar biases run +4 to +169 MW in the solar-active sample. All four latest wind forecasts underestimate available wind on average, by 175 to 622 MW.

| Forecast, MW | Oldest mean MAE | Middle mean MAE | Latest mean MAE | Latest mean bias | Latest median MAE |
|---|---:|---:|---:|---:|---:|
| Solar, forecast ≥100 MW | 1,291 | 1,235 | 1,163 | +117 | 1,162 |
| Wind, all hours | 1,641 | 1,528 | 1,390 | −422 | 1,388 |

Higher forecast-minus-outturn renewable errors coincide with higher spread. This follows chiefly from settlement repricing. An overforecast of available renewable supply can leave the system short at settlement relative to the auction. This is an interpretation of the association and the price-leg decomposition. The exact balancing mechanism is undisclosed, and the outturn and forecast error are diagnostic labels available after the gate. The average wind bias alone does not give a usable trading rule.

| Diagnostic and mean high−low feature gap | Day-ahead price | Settlement | Spread | 95% interval for spread |
|---|---:|---:|---:|---:|
| Solar forecast minus outturn, +3,130 MW | +3.26 | +58.24 | +54.98 | +47.43 to +62.68 |
| Wind forecast minus outturn, +3,745 MW | +1.67 | +71.21 | +69.53 | +64.09 to +74.64 |
| Realised minus forecast net inflexible load, +4,959 MW | +4.61 | +99.62 | +95.01 | +90.90 to +98.97 |

Prices in these tables are EUR/MWh. The net surprise is renewable forecast minus outturn summed over solar and wind, less load forecast minus outturn. Net inflexible load is inflexible demand less available solar and wind.

## Gate-safe contrasts

Each contrast subtracts the bottom feature quartile's mean from the top quartile's mean, using within-stratum feature ranks and subtracting the stratum mean from each outcome. The main contrasts stratify by calendar month including year, UTC hour, weekday versus weekend, and whether forecast net inflexible load is above its own calendar-stratum median. Rank ties can leave uneven selections. Intervals resample 1,000 sets of seven-day blocks with the observed strata held fixed. Treat them as exploratory sampling ranges because the analysis inspects many signals.

| Gate feature | Mean high−low gap, MW | High−low forecast-minus-outturn, MW | High−low spread, EUR/MWh | 95% range |
|---|---:|---:|---:|---:|
| Latest solar level | +1,469 | −830 | −9.80 | −18.69 to −0.68 |
| Solar latest minus oldest | +898 | −554 | −13.61 | −21.28 to −6.43 |
| Solar latest minus middle | +637 | −516 | −15.92 | −23.74 to −7.96 |
| Latest wind level | +2,785 | −410 | −5.33 | −9.98 to −0.15 |
| Wind latest minus oldest | +1,698 | −349 | −7.41 | −12.84 to −1.47 |
| Wind latest minus middle | +1,154 | −426 | −11.28 | −16.78 to −5.65 |
| Solar forecaster 2 minus other three | +1,739 | +57 | +0.48 | −7.99 to +9.08 |
| Wind forecaster 2 minus other three | +2,018 | +40 | +1.46 | −3.52 to +6.64 |

Larger upward revisions coincided with underforecast renewable generation in relative terms even after the update. This is consistent with partially incorporated information and offers a potential reason that the revisions help predict spreads. For the latest-minus-middle contrast, settlement fell €18.57/MWh for solar and €15.49/MWh for wind, against day-ahead reductions of €2.65 and €4.21.

For the time-of-day breakdown below, contrasts condition on the same calendar strata and omit the net-load split so fewer observations are lost to small strata. In 2023 H1, 2023 H2 and 2024 through the cutoff, solar's latest-minus-oldest contrasts with the net-load split were −€17.45, −€2.63 and −€25.51. Wind's latest-minus-middle contrasts were −€8.28, −€11.59 and −€15.58. Solar is more concentrated in daylight and more variable over time.

| Hours UTC | Solar surprise | Solar latest−oldest | Wind surprise | Wind latest−oldest |
|---|---:|---:|---:|---:|
| 00–05 | +2.75 | −10.17 | +68.00 | −13.96 |
| 06–09 | +41.82 | −11.45 | +72.33 | −12.75 |
| 10–14 | +92.89 | −20.97 | +74.32 | −7.04 |
| 15–18 | +34.46 | −12.94 | +84.06 | −8.27 |
| 19–23 | +14.87 | −4.04 | +89.10 | −10.91 |

At 10–14 UTC, the solar revision interval was −€30.30 to −€11.51 with 610 hours per group. At 19–23 it spanned −€17.48 to +€9.46 with 23 solar-active hours per group. Night and shoulder-hour solar estimates rely on few solar-active observations.

## Uncertainty

- Latest-run wind provider dispersion, measured as the standard deviation of the four providers, predicts greater absolute wind error. High versus low dispersion within the main strata meant +270 MW absolute error (+154 to +393), +€1.33/MWh absolute spread (−1.10 to +3.80) and +2.91 percentage points in the chance of absolute spread above €30/MWh (−0.34 to +5.93). The link to spread risk is weaker than the link to wind forecast error.
- The hourly within-provider quarter-hour wind range, averaged across providers, shows more spread-risk information. For a +1,092 MW high−low difference in hourly range, absolute wind error rose by +390 MW (+317 to +473), absolute spread by +€2.73/MWh (+0.98 to +4.63), and the chance of absolute spread above €30/MWh by +2.65 percentage points (+0.14 to +5.20). These are small changes relative to the price uncertainty in the rolling comparisons.
- Solar dispersion added +27 MW (−82 to +135) in absolute solar error and −€2.94/MWh (−7.42 to +1.62) in absolute spread. The solar quarter-hour swing contrast was −€0.24/MWh (−2.66 to +2.45) in absolute spread.

## Chronological comparison inside discovery

A fixed-penalty Ridge model uses direct spread as its target. It was refit at each month start from July 2023 through March 2024 on earlier months, dropping the prior day so a fit never includes hours that were unreleased at the first gate. The calendar uses UTC hour, weekend status and first and second annual harmonics. The latest-outlook baseline adds ensemble wind, solar and load levels, announced thermal capacity, and installed wind and solar capacity. Each revision adds latest minus middle and latest minus oldest. The model standardizes predictors with training-only means and standard deviations and uses alpha 50. April was dropped in this comparison to use whole evaluation months.

| Inputs | Spread MAE | Spread RMSE | EUR per hour | EUR per active hour, top 6 each day |
|---|---:|---:|---:|---:|
| Calendar | 37.72 | 48.96 | 2.51 | 5.69 |
| Latest outlook | 38.48 | 50.22 | 1.25 | 6.81 |
| Latest + renewable revisions | 38.20 | 49.83 | 2.71 | 9.50 |
| Latest + provider 2 gaps | 38.68 | 50.41 | 1.23 | 6.19 |
| Latest + disagreement and quarter-hour swings | 38.37 | 50.10 | 1.20 | 6.02 |
| Latest + all renewable detail | 38.30 | 49.93 | 2.34 | 7.28 |
| Latest + load revisions | 38.08 | 49.76 | 2.47 | 7.43 |
| Latest + renewable and load revisions | 37.72 | 49.29 | 3.95 | 11.75 |
| Calendar + renewable revisions | 37.18 | 48.46 | 5.47 | 9.84 |
| Calendar + load revisions | 37.39 | 48.62 | 3.38 | 9.63 |
| Calendar + renewable and load revisions | 36.82 | 48.07 | 6.81 | 11.00 |

EUR figures assume a 1 MWh fill in the predicted direction. The top-six proxy uses the largest six absolute predictions for each day. It neither counts orders that fail to clear nor estimates clearing-price impact or settlement feedback. For all-hour EUR relative to the latest-outlook baseline, renewable revisions added €1.46/hour (paired seven-day block interval −0.28 to +3.25) and improved seven of nine months. Renewable plus load revisions added €2.70/hour (+0.93 to +4.59) and improved all nine months. Relative to the calendar model, adding revisions for all three technologies yielded €4.29/hour (+0.62 to +8.00). The improvement over calendar plus load revisions was €3.43/hour (+0.93 to +5.82), and over calendar plus renewable revisions it was €1.34/hour (−0.43 to +3.24). Adding renewable revisions to the latest-plus-load-revisions model improved the score by €1.48/hour (−0.07 to +3.26). The latest-plus-all-revisions model improved €1.44/hour versus calendar alone (−3.32 to +6.12). The pooled prediction error remained near €48–50/MWh RMSE. These comparisons are exploratory, and the remaining dates are needed to check how stable this ranking is.

A first comparison for a reserved period would compare the calendar plus revisions model with the same construction using latest fields, and score fill-aware EUR. The variation across baselines in the discovery sample makes that comparison important. Solar daylight and wind quarter-hour swing are plausible interactions to check, with the swing oriented toward risk rather than a directional position. The results above measure associations and simulated full-fill economics on the discovery period.
