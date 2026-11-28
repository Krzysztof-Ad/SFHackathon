# Nine synoptic features on settled competition auctions

The nine-feature extension from `c48b28e` adds same-day forecast revision means and slopes, wind-provider disagreement in level and ramp, and residual-load range and three-hour ramps. We reconstructed these transforms from the research note because the original fitted artifact and feature code were unavailable in the research checkout. Each centered three-hour revision average requires all three products. All lag and lead transforms stop at UTC day boundaries. The two spread heads use the pinned V3 50/50 Ridge and histogram gradient boosting implementations and freeze on 19,687 released hours ending before March 31, 2025 at 12:00 UTC. The fit is fixed across the full April–July test. [Team synoptic feature study](https://github.com/Krzysztof-Ad/SFHackathon/blob/c48b28e/research/application/synoptic-day-profile-and-phase-shift.md) · [Replay](../methods/replay_synoptic_live.py)

Each model receives the identical V3-shaped feature matrix and recent 21-day context. The replay applies the pinned V3 stale realized cutoff at D−2 noon, as in the repo’s historical reconstruction. The data use reconstructed gate snapshots from the ledger through May and the thermal collector’s captured gate input frames from June 2 onward. The comparison preserves the submitted limits as its record of the production writer’s asynchronous state. To preserve its actual baseline, we add only the paired spread prediction difference to the submitted V3 bid and ask. This holds the incumbent clearing signal, native 20 MW side cap, one row and quote width fixed. The median absolute change in quotes was €3.66/MWh and the 95th percentile was €12.80/MWh. [Pinned V3 gate reconstruction](../methods/replay_model_combination.py) · [Gate rules](../../task/data-and-timing.md)

## Matched curves

All 1,992 eligible hours on 83 complete days matched released auction curves. Seven dates were omitted due to mixed-size, incomplete or nonstandard incumbent books. After removing the accepted team orders, we insert each book separately and reclear while keeping the other orders and actual settlement fixed. Reinserting V3 recovered €238,874.31 versus the official €238,874.20. The largest hourly difference was €0.0994. The stress columns shade the limit away by the stated amount, reclear and charge that amount on filled MWh. [Curve implementation](../methods/paper_v3_allocation_curves.py)

| Simulated delivery | Complete days | V3 gross EUR | Synoptic gross EUR | Gross lift EUR | €5 stress lift EUR | Gross worst V3 / synoptic EUR | Gross lift excluding top two days EUR |
|---|---:|---:|---:|---:|---:|---:|---:|
| April 12–30 | 17 | 14,986.64 | 5,847.43 | −9,139.21 | −5,499.31 | −19,916 / −31,497 | −36,932.00 |
| May 1–15 | 14 | 23,638.42 | 10,462.63 | −13,175.79 | −10,818.87 | −13,255 / −15,432 | −21,069.85 |
| May 16–31 | 15 | 114,243.88 | 139,516.11 | +25,272.23 | +20,475.56 | −22,563 / −18,452 | −6,375.41 |
| June 1–25 | 23 | 42,781.50 | 55,067.85 | +12,286.35 | +15,969.85 | −21,439 / −21,177 | +1,414.46 |
| June 26–July 10 | 14 | 43,223.87 | 39,485.79 | −3,738.08 | −4,074.76 | −20,632 / −21,252 | −10,952.34 |
| **Combined** | **83** | **238,874.31** | **250,379.82** | **+11,505.51** | **+16,052.46** | **−22,563 / −31,497** | **−41,928.86** |

May 21 and April 24 supplied €27,684 and €25,751 of the €11,506 gross lift. The largest gross relative loss was €26,805 on April 20. Synoptic reduced losing days from 32 to 29 but increased gross drawdown from €48,636 to €57,912. At €5 adverse it lost its edge after dropping two best relative days. At €15 adverse it earned €330 versus −€19,143 for V3 and retained €5,416 of relative edge after dropping two best relative days. Overall spread correlation improved from 0.1265 to 0.1530. The 37 captured-context days earned an €8,548 lift, which fell to −€2,754 after dropping their two best relative days. Gross downside and date concentration favor retaining V3.

## Reproduce

`ARCHIVE` is the organizer archive directory and `INPUTS` is the local immutable replay input folder `~/.local/state/sfhackathon/research/auction-allocation-20261128/synoptic-inputs/`. It contains a read-only copy of the ledger, 83 released curve files, 37 captured context frames and the frozen training panel. The live writer’s ledger is outside this folder. The replay does not access the game API.

```sh
uv run --locked python research/methods/replay_synoptic_live.py \
  --archive "$ARCHIVE" --training-panel "$INPUTS/training-da-gates.parquet" \
  --ledger "$INPUTS/ledger.sqlite3" --gate-frames "$INPUTS/gate-frames" \
  --curves "$INPUTS"/curves/*.parquet --through 2025-07-10
```

Add `--output PATH` for hourly cash, fills and paired forecast diagnostics. The matched reference output `synoptic-live-verified.parquet` has 15,936 rows and SHA-256 `5bc8222333c8d7777130654147d2390eaff3362e6fe8719ef8f9f49ef271b738`.

[[v3-auction-allocation]] · [[daylight-midpoint-ladders]]
