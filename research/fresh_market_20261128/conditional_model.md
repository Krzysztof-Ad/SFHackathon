# Conditional settlement given a possible auction price

The gate model asks how expected settlement changes if an hourly buy or sell actually fills. For each possible clearing price it estimates settlement as that price plus a learned conditional spread. A EUR 1 increase in the auction can change the predicted spread in either direction. The model has access to same-hour auction prices only as training observations and hypothetical order-pricing scenarios. Its gate inputs and historical features follow the [competition task](../../task/README.md).

A histogram gradient boosting auction model uses UTC hour and weekend, mean provider forecasts by technology, demand net of renewables, announced thermal capacity, capacity minus net demand, and raw gas, coal and carbon quotes. Three cross-fits hold out interleaved whole weeks within the training archive to measure auction surprises. All weeks in this step precede the forecast window. Another shallow boosting model estimates spread from the surprise, absolute auction price, hour, weekend, renewable forecasts, the six revision signals and three recent forecast errors. Missing predictor values use the estimator's native missing-value routing.

For each target hour, add 31 equally weighted historical surprise quantiles to the auction forecast. The spread estimator prices each scenario. A buy clears the scenarios below its limit, and a sale clears those above its limit. Jointly choose disjoint sets maximizing the sum of signed predicted spreads after deducting EUR 3/MWh for each fill. Each chosen side posts the full available side cap. Limits fall midway between adjacent scenarios, with the allowed price extremes used for an all-scenario buy or sale. If both sides share a boundary the sale is two euro cents above the buy. The EUR 3 hurdle is a fixed assumption about adverse costs, and pooled training surprises approximate the future distribution across all hours and seasons.

## Discovery replay

Train through D−2 relative to the first date of each block. Hold the fit fixed through that block. Match limit prices strictly against the organizer's historical hourly price and settle each hypothetical one-MWh fill at the released settlement price. The table includes unfilled hours in the denominator. This check uses price-taking fills and excludes bid-induced effects on both price legs.

| Discovery block | Hours | Buy fills | Sell fills | EUR per offered hour at 1 MW per side |
|---|---:|---:|---:|---:|
| 2023 Oct–Dec | 2,208 | 919 | 939 | 6.43 |
| 2024 Jan–Feb | 1,440 | 383 | 903 | 8.45 |
| 2024 Mar–Apr 18 | 1,176 | 515 | 492 | 1.73 |

The final discovery block produced considerably less EUR per offered hour. Auction forecast errors can change with the commodity regime, and competition orders can move both clearing and settlement. The reserved comparisons use the curve-insertion assumptions and dates in the [frozen protocol](protocol.md). The [candidate implementation](../../src/fresh_market_conditional.py) was fixed before those comparisons.
