# 24-hour synoptic day-profile and meteorological front phase-shift features

**Analyzed 28 November 2026 on organizer archive v0.4.9 (`2023-01-01` to `2024-12-31`, 17,532 settled hourly rows, zero-team baseline).** Evaluated strictly point-in-time on **12-month rolling monthly OOS across all of 2024** (monthly refits through `month_start − 12h` gate) and verified on exact **2024 `day_ahead_curves`** at 60 MW (`span=14`) and 180 MW (`span=22`) with empirical `FB1x` settlement feedback (`−€18.43/GW`). Tested directly on top of V3 (`src/strategy.py` feature set, zero changes to `P_DA`, `live.py`, or API traffic). Related notes: [[simulator-strategy]] · [[forecast-providers-and-renewables]] · [[curves-balancing-and-thermal-notices]] · [[v3-execution-and-pipeline-audit]].

## Motivation: the untouched "day-as-a-whole" niche

Existing models treat each delivery hour mostly in isolation (plus 1-hour neighbor diffs `h−1`, `h+1`), even though all 24 hourly products of delivery day `D` arrive together in `brief["outlook"]` and `get_forecasts()` at the same D−1 noon UTC gate:

1. **Synoptic revision coherence:** Single-hour forecast revisions (`rev_da_res_1_9`) contain hourly noise; averaging across a 3-hour centered window (`rev_res_3h_mean`) and the full 24-hour brief (`day_rev_res_mean`) isolates synoptic weather-front shifts that keep moving after the gate (`r(spread)` across 2023 / 2024 H1 / 2024 H2: `rev_res_3h_mean` = **`+0.165 / +0.146 / +0.189`**; `day_rev_res_mean` = **`+0.141 / +0.103 / +0.168`**).
2. **Meteorological front phase shift & daily provider mismatch:** When `wind_forecaster_1` (66.5% DA auction weight) and `wind_forecaster_3` (5.3% DA weight) disagree on the **arrival timing (phase)** of a wind ramp, `wind_phase_ramp_diff = diff(wind_f1) − diff(wind_f3)` keeps a consistent positive sign across all three periods (`+0.033 / +0.030 / +0.048`), paired with `rev_res_slope_2h = rev_da_res_1_9(h+1) − rev_da_res_1_9(h−1)` and daily-averaged wind misweighting (`day_wind_eq_minus_da`, `day_wind_f1_m_f3`).
3. **Multi-hour thermal unit-commitment & ramp stress:** Thermal plants face multi-hour start-up and ramp constraints, not just 1-hour steps. Three pure `brief["outlook"]` features — **`day_res_range`** (`max − min` of `da_res` within day, `r = −0.031 / −0.041 / −0.060`), **`res_ramp_3h_bwd`** (`da_res(h) − da_res(h−3)`, `r = +0.056 / +0.103 / +0.035`), and **`res_ramp_3h_fwd`** (`da_res(h+3) − da_res(h)`, `r = −0.013 / −0.022 / −0.051`, preserving `NaN` at day boundaries) — capture multi-hour thermal derating with zero extra API calls.

## 12-month rolling monthly OOS results (2024, 1 MW strict PIT)

All spread features below are added solely to `X_spread` (`50% Ridge(500) + 50% HGB`); `X_da` (`DA_MAE = €6.20/MWh`) and quote construction (`BUFFER = 4.5`) are held identical to V3 baseline:

| Config (`X_spread` additions, 0 extra API calls) | `corr(sp)` | 1 MW Gross | 1 MW `S5` | 1 MW `S15` | 1 MW Worst Day | Q1..Q4 Gross (EUR) |
|---|---:|---:|---:|---:|---:|---|
| `0_V3_base` | +0.2200 | +€72,937 | +€45,617 | +€12,304 | −€1,988 | `[+12.1k, +18.4k, +20.4k, +22.0k]` |
| `A_syn_rev_compact(3)` *(3 rev averages)* | +0.2305 | +€81,960 | +€49,920 | +€11,858 | −€2,417 | `[+13.7k, +21.0k, +22.7k, +24.6k]` |
| `C_syn_rev+phase(6)` | +0.2301 | **+€83,057** | +€47,771 | +€11,816 | −€2,417 | `[+16.0k, +17.6k, +22.8k, +26.7k]` |
| **`D_syn_rev+phase+prof(9)`** | **+0.2414** | **+€81,882 (+12.3%)** | **+€53,582 (+17.5%)** | **+€16,753 (+36.2%)** | **−€1,678 (−15.6%)** | **`[+16.0k, +17.4k, +23.6k, +24.9k]`** |

**Exact 9 features in `D_syn_rev+phase+prof(9)`** (computed strictly within each delivery day `day_key = idx.normalize()`, preserving boundary `NaN`s):
- `day_rev_res_mean`, `rev_res_3h_mean`, `rev_res_slope_2h` (from `rev_da_res_1_9`)
- `day_wind_eq_minus_da`, `day_wind_f1_m_f3`, `wind_phase_ramp_diff` (from `brief["outlook"]`)
- `day_res_range`, `res_ramp_3h_bwd`, `res_ramp_3h_fwd` (from `da_res` in `brief["outlook"]`)

## Real 2024 `day_ahead_curves` verification (60 MW & 180 MW, rolling monthly OOS)

Exact step-curve auction clearing (`C0`) and empirical virtual settlement feedback (`FB1x`: `−€18.43/GW` from [[curves-balancing-and-thermal-notices]]):

| Config | 60 MW `C0` | 60 MW `FB1x` | 60 MW Worst Day | 180 MW `C0` | 180 MW `FB1x` | 180 MW Worst Day |
|---|---:|---:|---:|---:|---:|---:|
| `0_V3_base` | +€3,964,057 | +€3,683,713 | −€114,142 | +€9,905,522 | +€8,118,434 | −€320,952 |
| `C_syn_rev+phase(6)` | +€4,167,852 | +€3,888,155 | −€126,712 | +€10,431,294 | +€8,639,211 | −€363,651 |
| **`D_syn_rev+phase+prof(9)`** | **+€4,355,478 (+9.9%)** | **+€4,078,237 (+10.7%)** | **−€104,453 (−8.5%)** | **+€10,838,737 (+9.4%)** | **+€9,076,154 (+11.8%)** | **−€281,209 (−12.4%)** |

## Rejected low-risk niches tested in the same study (do NOT ship)

1. **Post-hoc cross-hour smoothing of `pred_sp` (`3h` filter / `day_blend`):** Even though actual spreads have `+0.831` lag-1h autocorrelation, V3's `pred_sp` already has `+0.849–0.881` lag-1h autocorrelation; smoothing it further degraded both `corr(sp)` (`+0.156 → +0.132`) and `S15` (`+€9,680 → +€6,019`).
2. **Static asymmetric buy/sell buffers (`b6/s3.5`, `b7/s3.5`) & low-`util` buy guard:** Reduced worst-day loss modestly (`−€1,839 → −€1,595`), but gave up gross P&L in H2 (`−€1k` to `−€1.4k`) and did not improve `S5`/`S15` cleanly across halves.
3. **Commodity forward-curve term slope (`gas/coal/co2` prompt `D − D+30`):** Looked attractive on frozen H1/H2, but on 12-month rolling monthly OOS it **worsened `DA_MAE` (`€6.20 → €6.27`)** and degraded spread correlation (`+0.2200 → +0.2151`) and `S5` (`€45.6k → €44.6k`) because its mean flipped sign between H1 (`+€1.84`) and H2 (`−€0.60`).

## Open validation step
Verify `D_syn_rev+phase+prof(9)` on the 101+ settled live 2025 days alongside `DA_v2` and the 15-minute features in [Team ideas](../../docs/ideas/index.md) to confirm additive lift under multi-team live clearing.
