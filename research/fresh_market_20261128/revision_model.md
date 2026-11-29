# Forecast revision book

The revision model predicts the signed hourly settlement spread from hour of day, weekend, two annual harmonics and six matched-provider forecast revisions. Each revision compares the 1-hour vintage against either the 9- or 17-hour vintage before gate. The underlying discovery study found that upward renewable revisions preceded lower spreads and that load revisions improved the directional proxy. See [weather evidence](weather.md).

A standardized ridge regression with penalty 50 estimates the spread. A separate small gradient-boosted tree model estimates the day-ahead clearing price from UTC hour, weekend, commodity quotes, ensemble load, wind and solar, announced thermal MW, net load and headroom. The last quarter of the training dates supplies paired out-of-sample spread and auction residuals from fits on the preceding dates, leaving one day for release timing. The final forecasts use all eligible training data. Missing revisions receive training medians, all-missing revision columns receive zero, and the price trees handle missing values directly. The strategy does not use recent realised weather errors.

For each candidate threshold, simulated residual draws determine which auctions fill and the expected signed spread across those draws. The paired residuals preserve dependence between clearing surprises and spread surprises. Calibration centers auction errors at their median and spread errors at their mean. Thresholds use seven fixed auction-error quantiles from 1% to 99%. The strategy maximizes combined expected profit over uncrossed buy and sell limits including withdrawal. A chosen side uses the full per-side cap. The caller applies round bounds and handles book serialization. The pooled residual distribution assumes the dependence learned during calibration carries forward across hours and market regimes.

## Discovery walk-forward

Each block fitted once using data through two calendar days before the first delivery day. The read used Parquet date predicates ending before 19 April 2024. The price-taking proxy filled buys strictly below their limit and sells strictly above, at 20 MW each, and settled at the organizer's zero-team hourly price. Rounded EUR figures omit auction and settlement impact.

| Delivery block | Hours | Buy fills | Sell fills | Proxy P&L EUR |
|---|---:|---:|---:|---:|
| Jul–Sep 2023 | 2,208 | 1,518 | 552 | 161,167 |
| Oct–Dec 2023 | 2,208 | 1,784 | 278 | 230,202 |
| Jan–18 Apr 2024 | 2,616 | 746 | 1,797 | 485,997 |

The rule and its constants were fixed before this walk-forward. The protocol's primary score inserts bids into the historical auction curves. Other teams can change clearing and settlement in live rounds. [Comparison protocol](protocol.md) · [Competition scoring and fill mechanics](../../task/README.md)
