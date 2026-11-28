# Choosing between V3 and thermal forecasts at the gate

Two deterministic rules were specified before scoring. The plateau rule switches between the accepted V3 pair of quotes and just one challenger’s pair per hour. It uses the challenger when gate residual demand divided by announced thermal MW is in `[0.21, 0.36)` or `[0.45, 0.53)`. These were the flatter regimes in the independent auction impact replay. The fuel-switch rule uses the challenger in `[0.36, 0.45)` when the gate gas marginal cost exceeds the coal marginal cost. It uses the thermal model’s `1.69 × gas + 0.33 × CO₂` for gas and `coal / 0.38 + 0.90 × CO₂` for coal. The remaining hours use V3. [Forecast-depth comparison](v3-auction-allocation.md#later-phases) · [Competition data timing](../../task/data-and-timing.md)

We scored two challengers separately. The physical challenger uses the corrected day-ahead forecast and a blend of the two-stage physical spread with V3’s spread. Trailed thermal uses the same clearing forecast and V4’s spread with a 25% weight on the last 24 released hourly spreads. Utilization uses the same provider weights as the auction reconstruction. Fuel prices are the last exact-maturity quotes published by the corresponding gate. The deck of tested policies comprises the same two switches applied separately to each model. [Thermal model definitions](https://github.com/Krzysztof-Ad/SFHackathon/blob/5644d00df68a5251b5b3e04753011fab2ad4eb46/research/methods/thermal_gate/README.md)

## Matched single-row results

The source records exact curve insertion after removing our market order, at an identical 20 MW offered per hour and side. Own official 20 MW quotes or verified V3 shadows were used as the reference for the thermal replays. The April and early May quotes were reconstructed with fits locked at March 31. The May and June paper prices were frozen before clearing. The gate is evaluated as a new rule on those frozen prices. Full delivery days, checksummed paper prices and unchanged actual settlement are required. The €5 column subtracts €5 per filled MWh from each replayed book, preserving the gross replay’s fills. [Source scorer](https://github.com/Krzysztof-Ad/SFHackathon/blob/5644d00df68a5251b5b3e04753011fab2ad4eb46/research/methods/thermal_gate/score.py) · [Rule replay](../methods/replay_thermal_selection.py)

| Delivery window | Hours | Plateau hours | V3 gross EUR | Physical plateau lift gross / €5 | Trailed plateau lift gross / €5 | Physical always lift gross | Trailed always lift gross |
|---|---:|---:|---:|---:|---:|---:|---:|
| April 12–30 reconstructed | 456 | 229 | 12,116.61 | +24,554.25 / +24,654.25 | −3,133.40 / −2,833.40 | +46,393.85 | +25,711.68 |
| May 1–10 reconstructed | 240 | 115 | 5,874.23 | +659.11 / +1,959.11 | −1,258.35 / +1,541.65 | +1,659.10 | −22,711.64 |
| May 16–31 frozen | 384 | 210 | 129,834.04 | +2,834.95 / +4,034.95 | +11,777.57 / +12,771.78 | +16,802.32 | +39,382.66 |
| June 1–9 frozen | 216 | 93 | 15,000.41 | +3,900.35 / +5,800.35 | +13,113.82 / +15,213.82 | +5,052.73 | +22,969.94 |

Removing the two days with the largest paired gross gains in each period reduced physical plateau lift to −€81, −€5,664, −€9,573 and −€8,729. The corresponding trailed plateau lifts were −€32,002, −€15,318, −€929 and −€1,217. The physical plateau switch improved gross worst-day loss in April from €19,916 to €8,268 and in June from €12,498 to €6,536. It worsened May frozen worst-day loss from €22,563 to €25,905. Unrestricted trailed thermal was stronger in the two frozen periods, retaining +€6,932 in May and +€4,545 in June after excluding its two best paired days. It also lost €22,712 in the earlier May reconstruction. No tested switch has sufficiently broad support to change the default.

The fuel-switch gate was inactive. Gate-known gas minus coal marginal cost ranged from −€263.95 to −€209.39/MWh across the sample. This covered 354 hours in the transition utilization range, so the fuel requirement eliminated every switch. The quotes and resulting ranking come from the simulator’s published series and the thermal model’s assumed efficiency and emissions factors. [Commodity units and maturities](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#commodity-quote-rows)

## Attribution by forecast regime

The low-utilization regime cleared at a median near €9/MWh throughout. Its mean realised spread moved from +€28 and +€44 in the reconstructed April and May slices to −€13 and −€27 in the frozen May and June slices. Physical and trailed thermal both lost cash relative to V3 in that regime in each reconstructed slice and gained cash in both frozen slices. Likewise, the corrected DA forecast below €40/MWh marked hours where both challengers changed from a loss relative to V3 in the reconstructions to a gain in the frozen windows. Thresholds and features in these attribution tables were used to describe results only. Actual DA and realised spread are released labels.

The gas-plateau bin cleared at a median €107–118/MWh. On those hours the two-stage physical book’s paired gross lift was +€13,690, +€245, +€2,148 and +€7,931 across the four periods. The coal plateau shifted the other way in June, from +€687 in May frozen to −€4,031 in June. Availability below 98% of the median for the same hour over the seven preceding gate outlooks characterized 193 April reconstruction hours and 113 June frozen hours. Trailed thermal’s paired lift on those hours changed from −€16,060 to +€14,980. This operational measure uses announced available capacity. Outage-notice revisions would need independent point-in-time attribution.

## Reproduce

Generate the historical and predeadline curve score files with the linked thermal scorer at 20 MW. The local inputs are under `~/.local/state/sfhackathon/research/auction-allocation-20261128/physical-gates/`. They include existing exact-curve marks, gate-only outlook columns and fuel quote snapshots. The rule script also accepts the local ledger to recover outlooks.

```sh
uv run --locked python research/methods/replay_thermal_selection.py \
  --scores "$INPUTS/scores-history.parquet" "$INPUTS/scores-forward.parquet" \
  --quotes "$INPUTS/quotes" --outlook "$INPUTS/gate-outlook.parquet"
```

[[v3-auction-allocation]] · [[auction-challengers]]
