# Data and timing

Predict the hourly spread `settlement price − day-ahead price` from information available at the auction gate. A positive spread rewards filled buys and a negative spread rewards filled sells. Historical prices and curves are the **zero-team baseline**. In live play, team orders can move the auction price, and team positions can affect settlement. The kit leaves the exact settlement mechanics undisclosed. [Game description](sf-hackathon-competition-0.4.9/02_game-description.md#the-market)

## The two clocks

- **Simulated time.** Each round covers one UTC delivery day with 24 hourly products. Its gate is 12:00 UTC on the preceding day. Historical rows use `gate_utc` and the brief uses `simulated_gate_at`. Use `products` and `product_ends` from the brief for exact product bounds, with exclusive ends. [Times, intervals and units](sf-hackathon-competition-0.4.9/05_data-reference.md#times-intervals-and-units)
- **Real time.** Budget from `submission_deadline − server_time` in the same status response. Brief preparation uses part of that budget. The opening round lasts 30 minutes, followed by phases with 60-second, 30-second and 20-second rounds. [Schedule and rules](sf-hackathon-competition-0.4.9/03_competition-start.md#schedule-and-rules) · [Competition timing](sf-hackathon-competition-0.4.9/03_competition-start.md#competition-timing)

## Reconstruct the gate

The verified historical ZIP becomes available at round 1 and contains roughly two years of monthly Parquet files. Use `manifest.json` for the release cutoff, coverage, types, units and optional fields. `outlook_hourly` gives the gate snapshot on the order grid, and `outlook_15m` preserves quarter-hour detail. For live decisions, start with the current brief’s `outlook`. [Historical files](sf-hackathon-competition-0.4.9/05_data-reference.md#historical-files) · [Download historical data](sf-hackathon-competition-0.4.9/04_client-guide.md#download-historical-data)

| Input | Point-in-time rule |
| --- | --- |
| Forecasts | Select the latest `create_date_utc` at or before the gate per `technology`, `forecaster` and `value_date_utc`. Providers issue runs 17, 9 and 1 hours before the gate. Preserve missing provider and interval pairs. Solar and wind are potential output before dispatch and curtailment. Load covers inflexible demand. |
| Thermal notices | Filter by `published_utc` at or before the gate. Take the highest eligible `version` per `event_id` before checking overlap with the delivery interval. A correction can move an event outside the requested window. |
| Fuel and carbon | Filter by `trade_date` at or before the gate, then take the latest quote per commodity and maturity. Commodity date filters select maturities. `get_commodity_curve()` returns one published run per request, so maturity coverage can differ from a curve assembled from quote history. |

Live feeds report their round and simulated release cutoff through `as_of_round_id` and `as_of_simulated_at`. Bound detailed feed requests with paired inclusive `delivery_from` and exclusive `delivery_to` for up to three UTC dates. Start with one day for forecasts. Forecast snapshots can become complete, while notices and quotes remain open to later revisions. Save snapshots when you need to reproduce a decision. [Detailed live feeds](sf-hackathon-competition-0.4.9/05_data-reference.md#detailed-live-feeds)

## What becomes visible after bidding

| Data | Release and use |
| --- | --- |
| Day-ahead curves | Historical curves describe the zero-team auction. Live curves include team orders and become available once the round settles. Check `days[].available`. |
| Settlement, realised fundamentals and own PnL | Live outcomes release after the entire hourly product ends. Check `realised_available` and `pnl_available`. Keep nulls even after a release, since an auction can lack a clearing price. Zero is a valid observation. |
| History boundary | The ZIP can stop part-way through a day. Unfinished hourly outcomes are null and unfinished quarter-hour outcomes are absent. `get_round_data()` covers the latest published delivery date and the two previous dates by default. A historical boundary day can have `source_round_id: null` with `available: true`. |

Use same-day auction outcomes and realised fundamentals as labels or diagnostics in backtests. Use earlier outcomes as live features only when already released. Refetch incomplete days, and reload affected cached results if `game.history_revision` changes. A day with `voided_by` populated is excluded from team PnL. After Finalize, the API uses the final cutoff and reports `view_kind: final`. [Day-ahead curves](sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves) · [Released hourly data](sf-hackathon-competition-0.4.9/05_data-reference.md#released-hourly-data) · [Missing values](sf-hackathon-competition-0.4.9/05_data-reference.md#missing-values-and-point-in-time-use) · [Recovery](sf-hackathon-competition-0.4.9/04_client-guide.md#handle-retries-and-errors)

## Units and field names

Power, forecasts, capacity and auction volume use MW. Multiply filled MW by the product duration in hours for MWh. Electricity prices and spreads use EUR/MWh, gas and coal use EUR/MWh thermal, carbon uses EUR/tonne and PnL uses EUR. Hourly realised prices average four quarter-hour prices. The historical `realised_price_eur_mwh` maps to live `market[].settlement_price_eur_mwh`. Team results retain `realised_price_eur_mwh`. [Times, intervals and units](sf-hackathon-competition-0.4.9/05_data-reference.md#times-intervals-and-units) · [Live field mapping](sf-hackathon-competition-0.4.9/05_data-reference.md#moving-from-historical-files-to-the-api)
