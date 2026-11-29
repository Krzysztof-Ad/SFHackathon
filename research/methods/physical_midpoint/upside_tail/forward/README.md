# December 10–21 untouched cohort

The observer sealed the twelve sets of paper books using the official round clock 11.40–15.97 seconds before their deadlines. The probability rule selected 20 of 288 products. Model probabilities averaged 22.3% versus an actual event rate of 12.5%; the seasonal baseline averaged 22.5%. Selected hours averaged 40.0% forecast probability and 15.0% realised incidence. The Brier scores were 0.1164 for the model and 0.1239 for the baseline. Conditional excess mean absolute errors were €20.10/MWh and €16.08/MWh respectively. [Reliability bins](reliability.csv) · [Calibration and severity](calibration.csv) · [Hashed orders, features and time receipts](receipt-index.csv)

| Portfolio | Cash | Difference vs native | Wins / ties / losses | Difference after €5 per changed net MWh | Difference excluding best two days |
|---|---:|---:|---:|---:|---:|
| Original V3 | +€29,878 | +€0 | 0 / 12 / 0 | +€0 | +€0 |
| Tail probability and severity | +€28,447 | −€1,431 | 3 / 7 / 2 | −€1,731 | −€2,286 |
| Nearest morning bid | +€28,513 | −€1,365 | 2 / 7 / 3 | −€1,545 | −€1,412 |
| Opposite price displacement | +€29,471 | −€406 | 2 / 7 / 3 | −€599 | −€711 |

The tail rule earned −€1,024 relative to the reverse and changed 60.00 net MWh in absolute value. Charging €5 per gross MWh to every book gives −€1,731 versus native for the tail and −€1,545 for the morning control. The nearest control had 0 crossed products, 0 duplicate buy limits and €0.00 of marginal-queue cash uncertainty. [All controls and stresses](cash.csv) · [Daily P&L](daily.csv) · [Hourly audit](hourly.parquet)

On December 13 at 10:00 and 11:00 UTC the model assigned 39.3% and 42.7% probability to an upward surprise. Settlement came in €111.80 and €145.76/MWh below V5 fair. The two buys added 12 and 12 MWh at spreads of −€71.89 and −€113.25/MWh, costing €2,222 relative to native. All counterfactuals use published settlement; the change in settlement caused by a different private book is unobservable.

The twelve full delivery dates contain 11 complete noon-to-noon public comparisons. The tail, nearest morning and actual team earned +€28,633, +€28,657 and +€30,064. The third-place threshold changed by +€43,926, leaving the tail −€15,293 relative to third. aLLMighty aLLMonds, gex and Els Quantre Fantàstics respectively earned +€58,010, +€38,967 and +€43,926. [All named peer comparisons](peer-cash.csv)
