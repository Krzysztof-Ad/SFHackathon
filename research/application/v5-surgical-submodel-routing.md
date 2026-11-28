# V5.1 surgical per-submodel feature routing on the pure physical architecture

**Analyzed 28 November 2026 on organizer archive v0.4.9 (`2023-01-01` to `2024-12-31`, 17,532 settled hourly rows, zero-team baseline).** Evaluated strictly point-in-time on **12-month rolling monthly OOS across all of 2024** (`DA_v2` OOS `MAE = €5.80/MWh`, 4 separate `50% Ridge(500) + 50% HGB` physical sub-models mapped via PIT monthly OLS balancing law + hardened `25%` trailing 24h spread + `BETA_CENTER = 0.55` + V5 Tight Front-Loaded `HybridOpt` on exact 2024 `day_ahead_curves`). Related notes: [[curves-balancing-and-thermal-notices]] · [[synoptic-day-profile-and-phase-shift]] · [[auction-challengers]] · [[v3-execution-and-pipeline-audit]].

## Why test per-submodel routing on V5?

In V5 (`2S_day`), the spread is built from four isolated physical sub-models (`load_err`, `wind_err`, `solar_err`, `th_gap`). We tested whether routing domain-specific features **exclusively to their matching sub-model** improves V5 without adding cross-technology noise:
- `wind_err` pack (`9f`, 0-API): `day_rev_wind_mean`, `rev_wind_3h_mean`, `rev_wind_slope_2h`, `wind_phase_ramp_diff`, `day_wind_f1_m_f3`, `day_wind_eq_minus_da`, `m15_wind_std`, `m15_wind_f3_std`, `wind_curv_1h`.
- `solar_err` pack (`5f`, 0-API): `day_rev_solar_mean`, `rev_solar_3h_mean`, `m15_solar_std`, `solar_curv_1h`, `solar_f4_sunset`.
- `load_err` pack (`7f`, 0-API): `day_rev_load_mean`, `rev_load_3h_mean`, `roll30_load_f2_err`, `roll30_load_f3_err`, `load_f4_morn_bias`, `load_curv_1h`, `m15_load_std`.
- `th_gap` 0-API pack (`5f`): `res_ramp_3h_fwd`, `res_curv_1h`, `day_rev_res_mean`, `rev_res_3h_mean`, `m15_res_std` (plus `NaN`-preserved intra-day ramps).
- `th_gap` **`thermal_notices` pack (`5f`, tiny cold-path `get_outage_notices()`)**: strictly PIT `ending_12h_mw` (`end_utc` in `[t−18h, t]`), `ending_6h_mw` (`[t−6h, t]`), `unavail_gate_mw`, `unavail_revised_mw`, `unplanned_active_mw` (max `version` per `event_id` for `published_utc <= gate_utc` **before** interval overlap).

## 1. Sub-model OOS accuracy (12-month rolling monthly 2024)

| Sub-model | `V5_base` (`r` / `R²` / `MAE MW`) | `V5.1_surg` (`r` / `R²` / `MAE MW`) | Verdict |
|---|---|---|---|
| `load_err` | `+0.3733` / `+0.1377` / `761.2` | `+0.3721` / `+0.1373` / `760.4` | Neutral / slight noise |
| `wind_err` | `+0.1696` / `+0.0034` / `1489.1` | `+0.1696` / `+0.0040` / `1483.8` | −5.3 MW MAE, neutral on spread |
| `solar_err` | `+0.2527` / `+0.0584` / `703.0` | `+0.2432` / `+0.0525` / `703.1` | Slight overfit on `R²` |
| `th_gap` (0-API) | `+0.3542` / `+0.1048` / `585.3` | `+0.3563` / `+0.1067` / `583.5` | Small gain |
| **`th_gap` (+ `thermal_notices`)** | **`+0.3542` / `+0.1048` / `585.3`** | **`+0.4860` / `+0.2305` / `538.2`** | **MASSIVE WIN (`R²` +120%, MAE −47.1 MW!)** |

## 2. Full 2024 rolling OOS P&L (1 MW & exact 60/180 MW `day_ahead_curves`)

### 1 MW rolling monthly OOS (`V5 Center β=0.55, m=4.0` and `Plain β=0, m=4.5`)

| Variant | `corr(sp)` | V5 (`β=0.55`) Gross | V5 `S5` | V5 `S15` | Plain (`β=0`) Gross / `S5` / `S15` | Q1..Q4 V5 Gross (EUR) |
|---|---:|---:|---:|---:|---|---|
| `V5_base` (`2S_day`) | +0.2731 | +€92,901 | +€60,242 | +€16,969 | `+91.4k / +59.9k / +24.7k` | `[+14.0k, +27.2k, +24.5k, +27.3k]` |
| `V5 + surg_SOLAR` | +0.2730 | +€94,496 | +€61,570 | +€17,054 | `+93.5k / +60.9k / +23.5k` | `[+13.5k, +27.8k, +25.7k, +27.5k]` |
| **`V5 + surg_TH(+Notices)`** | **+0.2826** | **+€95,498** | **+€63,152** | +€16,562 | **`+94.0k / +63.5k / +26.7k`** | **`[+14.5k, +27.5k, +25.1k, +28.4k]`** |
| `V5.1_ALL_0API` *(overfits!)* | +0.2677 | +€93,461 | +€57,970 | +€13,095 | `+89.3k / +56.4k / +21.1k` | `[+14.2k, +28.1k, +24.5k, +26.6k]` |
| `V5.1_ALL_+Notices` | +0.2778 | +€96,309 | +€61,515 | +€13,796 | `+93.9k / +58.2k / +23.6k` | `[+15.4k, +28.5k, +25.0k, +27.4k]` |

### Exact 2024 `day_ahead_curves` (60 MW & 180 MW, V5 Tight Front-Loaded `HybridOpt`, `FB1x`)

| Variant | 60 MW `C0` | 60 MW `FB1x` | 60 MW WD | 180 MW `C0` | 180 MW `FB1x` | 180 MW WD |
|---|---:|---:|---:|---:|---:|---:|
| `V5_base` | +€5,323,807 | +€4,929,099 | −€94,294 | +€14,784,358 | +€11,609,103 | −€283,126 |
| `V5 + surg_WIND` | +€5,290,822 | +€4,898,587 | −€97,535 | +€14,588,049 | +€11,430,719 | −€296,415 |
| **`V5 + surg_TH(+Notices)`** | **+€5,432,701 (+€109k)** | **+€5,037,191 (+€108k)** | −€95,297 | **+€15,069,079 (+€285k)** | **+€11,876,688 (+€268k)** | −€286,946 |
| `V5.1_ALL_0API` | +€5,186,768 | +€4,795,265 | −€97,199 | +€14,271,685 | +€11,126,389 | −€292,220 |

## Key conclusions
1. **Why `thermal_notices` thrives inside V5's isolated `th_gap` sub-model (resolving the earlier V4 mixed result in [[auction-challengers]]):** Adding outage notices directly to a noisy spread model (`std ≈ €53/MWh`) caused over-betting and lost −€495 across 2024 on V4. Routing the 5 PIT notice features (`ending_12h_mw`, `ending_6h_mw`, `unavail_gate_mw`, `unavail_revised_mw`, `unplanned_active_mw`) **exclusively into V5's `th_gap` sub-model** isolates the signal from wind/solar noise (`th_gap` OOS **`R² +0.105 → +0.231`, `r +0.354 → +0.486`, `MAE 585 → 538 MW`**), and the balancing law (`~€9.9/GW` on `th_gap`, half of wind/solar weight) scales its spread impact cleanly — beating `V5_base` in **all four quarters of 2024** and adding **`+€108k` at 60 MW** and **`+€268k` at 180 MW (`FB1x`)** with unchanged 1 MW worst day (`−€1,624`).
2. **Do NOT bloat V5's `load`, `wind`, or `solar` sub-models with 20+ extra collinear features:** `V5_base` (`2S_day`) already captures most of the 0-API renewable/load structure; dumping `V5.1_ALL_0API` onto all 4 sub-models **lost −€483k at 180 MW (`FB1x`)**. Keep `load`, `wind`, and `solar` lean!

## Open validation step
Validate `V5 + surg_TH(+Notices)` on the 150+ settled live 2025 days (verifying incremental `get_outage_notices()` SQLite persistence `PRIMARY KEY (event_id, version)` off the hot path) before enabling for Phase 4 (`180 MW`).
