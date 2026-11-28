# The trailing-spread switch on the 2024 archive

The switch uses the trailed thermal quotes on all 24 UTC products when the absolute mean settlement-minus-clearing spread over the previous 24 released hours exceeds €17.515647888/MWh. All other hours use pinned V3 `f0b3bba` quotes. The midpoint book averages both bid limits and both ask limits independently. The archive compares the rule fitted in 2025 with market conditions from 2024. Each underlying quote model fits separately before the opening gate of each half-year, and thermal’s trailing calculations use only gate-eligible outcomes. [Replay](../methods/replay_archive_thermal_switch.py) · [Gate rules](../../task/data-and-timing.md)

Every replay inserts each book into the same organizer zero-team curves at 20 MW per hourly side. Clearing and partial fills respond to the added orders. Settlement stays at the archived value. Stress subtracts €5 per filled MWh using the gross replay fills. The replay includes complete UTC delivery days. The December 31 archive boundary has only 12 released hours, so the second half ends December 30. [Auction data](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

| Period | Book | Gross EUR | €5 adverse EUR | Worst day EUR |
|---|---|---:|---:|---:|
| Jan–Jun | V3 | 656,531.60 | 298,175.55 | −48,415.31 |
| Jan–Jun | Thermal | 818,694.91 | 484,928.42 | −32,694.75 |
| Jan–Jun | Midpoint | 848,751.74 | 515,675.51 | −35,656.56 |
| Jan–Jun | Switch | 784,237.61 | 431,665.05 | −48,415.31 |
| Jul–Dec 30 | V3 | 346,532.82 | 483.27 | −34,295.52 |
| Jul–Dec 30 | Thermal | 1,056,181.42 | 732,901.23 | −39,388.32 |
| Jul–Dec 30 | Midpoint | 887,158.33 | 580,636.88 | −33,674.96 |
| Jul–Dec 30 | Switch | 897,769.54 | 551,550.54 | −26,177.58 |

The switch activated for 2,472 of 4,368 hours in H1 and 2,568 of 4,392 hours in H2. Always using thermal earned more than the switch in both periods. The switch cut the second-half worst-day loss by €8,117.94 relative to V3.

## Reproduce

Use the extracted organizer archive in `ARCHIVE`, the thermal research checkout at `a7b377a8f909d8cdbb6049157aa51598d1aec0fe` in `THERMAL_CHECKOUT`, the thermal fit-input directory in `FIT_SNAPSHOTS`, and a new path in `V3_HOURLY`. The fit directory contains `training-da-gates.parquet` and `training-prompt.parquet`; the replay builds each half-year's thermal fit from those inputs. The reference fit snapshots have SHA-256 `edcb88c5d8d0b54d6837323852443da2e8262e44d4bc73f671f29376966b6a8a` and `b3e86267720c217e2850d82080c5c0d6e1f6e068319184f206327d4b6b8b0120`, respectively. [Thermal fit source](https://github.com/Krzysztof-Ad/SFHackathon/tree/a7b377a8f909d8cdbb6049157aa51598d1aec0fe/research/methods/thermal_gate) · [V3 reconstruction](../methods/replay_model_combination.py)

```sh
uv run --locked python research/methods/replay_model_combination.py 2024-01-01 2024-12-31 \
  --archive "$ARCHIVE" --hourly "$V3_HOURLY"
uv run --locked python research/methods/replay_archive_thermal_switch.py \
  --archive "$ARCHIVE" --thermal-checkout "$THERMAL_CHECKOUT" \
  --fit-snapshots "$FIT_SNAPSHOTS" --v3-hourly "$V3_HOURLY"
```

Add `--hourly PATH` to save hourly cash and filled MWh for each book. Both commands read local data and fit models offline.

[[v3-auction-allocation]] · [[thermal-selection-gates]]
