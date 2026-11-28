# Small size changes on frozen 60 MW prices

The July 31–September 9 development window has 41 dates. The September 10–25 holdout has all 16 consecutive dates. The two rules and holdout cutoff were fixed before running the replay. Earlier research had already examined individual live price trials during the holdout, so this is a fresh comparison for the size rules on a chronological holdout. The replay checks game and round identity, accepted payload, predeadline UTC products and V5 forecast digest. It subtracts all accepted orders and reconciles every official clearing price and fill before scoring alternatives.

Both variants retain the entire quote grid of either pinned V3 or the same ladder translated toward the frozen untrailed V5 fair price by at most €5/MWh. The capped price recipe exactly recovered all 480 accepted order prices and sizes on September 12. The identical-price control offers ten 6 MW rungs per side. Both variants change only 06–17 UTC.

- **Inward half-MW** moves 0.5 MW from each of the outer five rungs to the corresponding inner five. Both sides still offer 60 MW per product.
- **Opposing outer taper** reduces the four outermost rungs by 1.5 MW on the unsupported side when the mean of the trailing 24 released marks and the freeze-time direct spread agree in sign. The supported side still offers 60 MW, the other offers 54 MW, and conflicts or missing signals keep both sides at 60 MW.

## Matched 16-date holdout

| Price basis and rule | Gross edge EUR | Gross edge excluding best two EUR | €5/MWh cash edge EUR | Outward quotes plus €5/MWh cash edge EUR | Feedback sensitivity edge EUR |
|---|---:|---:|---:|---:|---:|
| Native V3 inward | +2,014.84 | −868.49 | +986.75 | +903.39 | +1,656.41 |
| Native V3 opposing taper | −558.65 | −686.69 | −416.15 | −536.12 | −474.01 |
| Capped V5 inward | +2,285.35 | +45.01 | +1,257.92 | +1,266.83 | +1,866.33 |
| Capped V5 opposing taper | −633.62 | −636.41 | −536.12 | −292.94 | −582.22 |

The capped control earned €123,012.22, compared with €107,698.45 for equal-size native V3. Inward sizing added 205.49 filled MWh on capped prices, including 82.99 additional MWh settled at a loss. Nine dates improved and the worst day deepened by €50.11 to −€10,124.95. The €892.69 and €1,347.65 gains on September 19 and 24 accounted for almost all gross lift. After removing the best two dates for each sensitivity, the capped inward edges were −€799.92 for the €5 cash charge, −€1,018.03 for outward quotes and charge, and −€290.48 for feedback. The taper saved 3 adverse MWh on capped prices and reduced cash, with only three days showing a material effect.

A paired circular three-day block bootstrap gave a 90% gross edge interval of +€29 to +€4,575 for capped inward and −€808 to +€5,022 for native inward. Under outward quotes plus the €5/MWh charge the capped inward interval was −€1,104 to +€3,803. The intervals summarize sensitivity to resampling this small sample of daily blocks. The development gross inward edges were +€8,897 on native prices and +€8,651 on capped prices. The development taper gained +€1,784 and +€1,747 respectively, then reversed in the holdout.

The gross replay uses observed rival offers and released settlement. The first stress charges €5 per filled MWh without changing orders. The second moves both sides €5 farther from the center, reclears, then charges €5 per filled MWh. The feedback sensitivity moves settlement by −€0.06/MWh for each incremental signed MW compared with the official position. This is an illustrative coefficient. All recorded equal-price queue cash intervals collapsed. The inward rule increases fills with small average gains and loses its apparent edge once the two strongest dates and adverse costs are combined.

## Reproduce

Supply the gate-frozen wider paper directory, released curves, frozen V5 forecasts and the local SQLite ledger. The replay uses the existing ledger path by default.

```sh
uv run python research/methods/replay_price_preserving_execution.py \
    --papers "$PAPERS" --curves "$CURVES" --forecasts "$V5_FORWARD" \
    --output "$OUTPUT/price-preserving-execution.parquet"
```

The local hourly Parquet has 16,416 rows and SHA-256 `2c0fb4d68da034e9fa282888976db295e4bc93e1654e4253bcb08dcaad66d6bd`. [Reclear and stress script](../methods/replay_price_preserving_execution.py) · [Initial wider-phase evidence](first-wider-phase-grading.md)
