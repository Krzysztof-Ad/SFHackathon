# Forensic Forecast Accuracy Audit: Clearing Price, Spread, Variance Budget, and Regularization Fixes

**Date:** 2026-11-29  
**Author:** kjanuszkiewicz1804 (Osoba 1)  
**Scope:** Strictly point-in-time (`gate_utc = D−1 12:00 UTC`) forensic accuracy audit of our live forecasting model (exact pinned V3 `f0b3bba`, `early_stopping=False`) and zero-API physical challenger (`V5.2`: `DA_v2 + 2S_day + th_jump + syn_wind_kink`) across **18 monthly rolling OOS folds (`2023-07..2024-12`, 549 days, `N = 13,188` settled hours)**, followed by exact `day_ahead_curves` verification of the discovered fixes at **60 MW (Phase 3)** and **180 MW (Phase 4)** (`FB = 0.0187 €/MWh/MW`).  
**Related notes:** [[v3-vulnerability-and-shift-decomposition]], [[v52-thgap-synergy-and-capped-v3]], [[top-three-public-returns]], [[curves-balancing-and-thermal-notices]]

---

## Executive Summary

1. **HGB is severely overfitting both live V3 Spread and V5's `wind_err`/`load_err` sub-models (`lr=0.1, max_iter=150, early_stopping=False`).**
   - Inside live pinned V3 (`f0b3bba`), standalone `spread_hgb` has **negative OOS `R² = −0.0184`**, **`Bias = +€3.18/MWh`**, and **`cal_slope = 0.457`** (massively overconfident), dragging the live `50/50` blend (`R² = +0.0432`, `r = +0.2304`) **below pure Ridge alone** (`R² = +0.0463`, `r = +0.2315`, `Bias = +€0.01`).
   - Inside V5.2, `HGB` also overfits the two most linear sub-models: **`wind_err` (`51.3%` of all spread MSE: Ridge `R² = +0.0205`, HGB `R² = −0.0436`!)** and **`load_err` (`16.9%` of MSE: Ridge `+0.1074`, HGB `+0.0299`)**, whereas `50/50` adds real nonlinear value on **`solar_err` (`23.4%` of MSE: `50/50 +0.0441` vs Ridge `+0.0150`)** and **`th_gap` (`2.6%` of MSE: `50/50 +0.2221`)**.
2. **The "Shrinkage Paradox" — why the exact same HGB fix CRUSHES on V5.2 (`+€429k` / `+€694k S5` at 180 MW) yet HURTS pinned `β = 0` V3 (`−€335k..−€536k`):**
   - **On V5.2 (which already scales quotes by `1/(1−β)`):** Replacing old HGB with regularized HGB (`learning_rate=0.03, max_leaf_nodes=12, min_samples_leaf=100, l2_regularization=30`) and per-submodel weights (`80R/20H` on `load_err` & `wind_err`, `50/50` on `solar_err` & `th_gap`) lifts OOS spread **`R²` by `+16.4%` (`+0.0544 → +0.0633`, `r +0.2492 → +0.2571`, `cal_slope 0.745 → 0.841`)** — our highest accuracy of any model tested! On 549-day exact curves (`P2_V5.2_optW+V3DAc`), it adds **`+€158k` at 60 MW** (`S5 +€233k`, `FB2x +€178k`, WD cut `−22.1%` from `−€91.0k → −€70.9k`) and **`+€429k` at 180 MW** (`+€560k` in 2024 alone; **`S5 +€694k`**, **`FB2x +€637k`**, **53,037 fewer MWh**, WD cut `−12.8%` from `−€245.3k → −€214.0k`).
   - **On pinned V3 (`f0b3bba`, `β = 0`, wide `€4.50..€35` ladder):** Because pinned V3 has no `1/(1−β)` amplification, overconfident old HGB (`slope = 0.457`) accidentally acted as a noisy fill-rate booster. Regularizing HGB or shrinking `pred_sp` shrinks `std(pred_sp)`, cuts filled MWh by `30k–79k`, and **loses `−€335k..−€736k` at 60 MW** (`−€752k..−€1.49M` at 180 MW). Do **NOT** regularize HGB inside `β = 0` V3 unless paired with `1/(1−β)` or a tighter ladder!
3. **V3's own clearing price (`DA`) model has `r = +0.406` residual autocorrelation — and with PIT `D−1..D−7` correction it actually BEATS `DA_v2`!**
   - Adding a 100% PIT `D−1..D−7` daily + same-hour residual correction to pinned V3's own DA model cuts `DA MAE` from **`6.16 → 5.75 EUR/MWh`** (`RMSE 9.49 → 8.86`, `p90|e| 14.9 → 13.3`), beating `DA_v2 + corr` (`5.90`).
   - Standalone on pinned V3 (`V5_V3_DAcorr_only`), it adds **`+€118.7k` at 60 MW (`S5 +€147.2k`, WD `−€100.5k → −€95.0k`)** and **`+€427.1k` at 180 MW (`S5 +€512.1k`, `FB2x +€490.0k`, WD `−€305.8k → −€290.8k`)** while *reducing* filled MWh (`−5.7k` / `−17.0k`). *(Caveat: strongest in `23H2`/`24H1` during fuel drift, slightly negative in `24H2` `−€35k`/`−€63k`.)*
4. **Where the remaining error lives (Variance Budget & Regime Biases):**
   - The linear balancing law already explains **`93.06%`** of spread variance (`MAE = 9.89`, flat `+19.0..+20.6 EUR/GW` across all `util` regimes — a 3-regime balancing law did not help: `R² 0.0544 → 0.0526`).
   - Of the remaining spread MSE, **`wind_err` drives `51.3%`**, **`solar_err` `23.4%`**, **`load_err` `16.9%`**, and **`th_gap` `2.6%`**.
   - Both V3 and V5.2 show systematic **`util`-regime spread biases**: **`−€3.56` to `−€5.84/MWh`** in `0.20–0.30` (explaining why V3 buys in `0.20–0.30` earned only `€7/h` in [[v3-vulnerability-and-shift-decomposition]]), **`+€4.80` to `+€5.19/MWh`** in `u >= 0.48`, and **`+€6.32` to `+€6.54/MWh`** in `u < 0.20` (plus V3 `DA MAE = 11.14`, `Bias = +€3.29` in curtailment).
   - **Residual mining:** `v3_da_err_roll7_sh` (7-day same-hour DA error) is the **#1 unmodeled pre-gate signal** still correlating with `V5.2` spread residuals (`r = +0.059`), and `th_jump_3d` (`+0.067`) / `day_mean_util` (`+0.051`) lead V3 spread residuals.

---

## 1. Clearing Price (`DA`) Accuracy (`2023-07..2024-12`, N = 13,188)

| Model | MAE | RMSE | Bias | OOS `R²` | `r` | Cal. Slope | `p90 \|err\|` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `V3 DA Ridge-only` | 10.83 | 13.47 | −1.04 | +0.8933 | +0.9456 | 0.986 | 21.4 |
| `V3 DA (live f0b3bba)` | 6.16 | 9.49 | +0.03 | +0.9471 | +0.9732 | 0.990 | 14.9 |
| `V3 DA + D−1..7 day corr` | 5.78 | 8.86 | −0.01 | +0.9538 | +0.9767 | 0.984 | 13.4 |
| **`V3 DA + day+sameH corr`** | **5.75** | **8.86** | **−0.02** | **+0.9538** | **+0.9767** | 0.986 | **13.3** |
| `DA_v2 raw (no corr)` | 6.33 | 9.71 | −0.16 | +0.9445 | +0.9719 | 0.988 | 15.2 |
| `DA_v2 + D−1..7 day corr` | 5.90 | 9.09 | −0.08 | +0.9515 | +0.9756 | 0.983 | 13.9 |
| `DA_v2 + day+sameH corr` | 5.89 | 9.09 | −0.09 | +0.9514 | +0.9755 | 0.984 | 13.8 |

*Why V3 DA beats `DA_v2` here:* Adding `gas_mc_cal + u_high + u_low` slightly hurt 2023H2 generalization compared to V3's lean `xd`, while the PIT `D−1..D−7` correction (`0.45 × day_corr + 0.35 × same_hour_roll7`, 100% known at D−1 12:00 UTC gate because all 24h of D−1 DA cleared at D−2 12:00 UTC) removes most of the `r = +0.406` residual autocorrelation.

---

## 2. Spread (`Settle − DA`) Accuracy, Calibration & HGB Regularization (`N = 13,188`)

| Spread Model | MAE | Bias | OOS `R²` | `r` | Cal. Slope | Notes |
|---|---:|---:|---:|---:|---:|---|
| `V3 HGB old (lr=0.1, live)` | 39.63 | +3.18 | **−0.0184** | +0.1867 | **0.457** | Severely overfit & positively biased |
| `V3 HGB reg (lr=0.03)` | 38.76 | +3.25 | +0.0196 | +0.1812 | 0.653 | Fixes negative `R²` & slope |
| `V3 live 50R/50H_old` | 38.18 | +1.59 | +0.0432 | +0.2304 | 0.709 | Worse than Ridge alone on `R²` & `r` |
| `V3 100% Ridge` | 37.91 | +0.01 | +0.0463 | +0.2315 | 0.730 | Zero bias, beats live 50/50 |
| `V3 75R/25H_old` | 37.90 | +0.80 | +0.0520 | +0.2393 | 0.772 | Best blend using existing old HGB |
| `V3 70R/30H_reg` | 37.88 | +0.98 | +0.0521 | +0.2344 | 0.826 | Well-calibrated (`slope 0.83`) |
| `V3_reg7 + 4 zero-API` | 37.76 | +1.35 | +0.0570 | +0.2444 | 0.845 | Adding `th_jump_1d/3d + day_mean_util/solar` |
| `V5.2 base (50/50 old)` | 37.80 | +1.07 | +0.0544 | +0.2492 | 0.745 | Untrailed V5.2 baseline |
| **`V5.2 optW (regHGB)`** | **37.66** | +1.09 | **+0.0633** | **+0.2571** | **0.841** | **`80R/20H` load & wind; `50/50` solar & th_gap** |
| `50/50 V3_reg7 + V5.2opt` | 37.69 | +1.03 | +0.0613 | +0.2513 | 0.870 | Highest calibration slope |
| `Oracle linear balancing` | 9.89 | +0.34 | **+0.9306** | +0.9647 | 1.001 | Physical law ceiling (`93.1%` of Var) |

---

## 3. Where Errors Live: Time Blocks, Utilization Regimes & Physical Variance Budget

### 3A. By 6-Hour Time Block (Explaining Live Morning/Evening Losses)

| Block | `V3 DA` MAE / Bias | `V3 Sp` `r` / Bias / Hit / Slope | `V5.2 Sp` `r` / Bias / Hit / Slope | Actual Sp Mean / Std |
|---|---:|---|---|---:|
| `00–05 Night` | 5.29 / +0.72 | `+0.289` / +2.54 / 58.5% / 0.71 | `+0.296` / +2.03 / 60.8% / 0.74 | −2.73 / 37.2 |
| `06–11 Morning` | 6.74 / −0.29 | `+0.238` / +1.89 / 58.3% / 0.74 | `+0.251` / +1.25 / 58.5% / 0.76 | **+5.00** / 56.2 |
| `12–17 Afternoon` | 6.79 / +0.02 | `+0.198` / +0.70 / 55.6% / 0.69 | `+0.220` / −0.72 / 56.4% / 0.74 | +1.89 / 60.1 |
| **`18–23 Evening`** | 5.84 / −0.35 | **`+0.181`** / +1.24 / **54.5%** / **0.61** | **`+0.216`** / +1.74 / **57.7%** / 0.70 | −4.20 / 47.2 |

*Key insight:* V3's **weakest block is `18–23 Evening`** (`r = +0.181`, hit `54.5%`, severely overconfident `slope = 0.61`), where `V5.2` delivers its largest correlation and hit-rate jump (`+0.181 → +0.216`, `54.5% → 57.7%`). In `06–11 Morning`, V3 under-predicts average spread by `+€1.89/MWh` (`DA` also biased `−€0.29`).

### 3B. By Utilization Regime (`util = da_res / thermal_announced_mw`)

| Regime | Hours | `V3 DA` MAE / Bias | `V3 Sp` `r` / Bias / Slope | `V5.2 Sp` `r` / Bias / Slope | Realized Bal. Slope |
|---|---:|---:|---|---|---:|
| `u < 0.20` (curtail) | 1,091 | **11.14 / +3.29** | `+0.222` / **+6.32** / 0.82 | `+0.259` / **+6.54** / 0.91 | +20.00 EUR/GW |
| `0.20 ≤ u < 0.30` | 2,570 | 4.73 / +0.01 | `+0.183` / **−3.56** / 0.57 | `+0.233` / **−5.84** / 0.70 | +19.47 EUR/GW |
| `0.30 ≤ u < 0.40` | 4,240 | 5.25 / −0.31 | `+0.191` / +1.83 / 0.56 | `+0.207` / +2.14 / 0.59 | +19.16 EUR/GW |
| `0.40 ≤ u < 0.48` | 2,705 | 7.84 / −0.18 | `+0.212` / +0.78 / 0.70 | `+0.228` / +0.21 / 0.74 | +20.58 EUR/GW |
| `u ≥ 0.48` (tight) | 2,582 | 5.23 / −0.56 | `+0.293` / **+5.19** / 0.86 | `+0.298` / **+4.80** / 0.84 | +19.00 EUR/GW |

### 3C. Physical Variance Budget of Unexplained Spread Error (`V5.2`, Total Var = `2,607.1`)

| Component | EUR MSE | % of V5.2 MSE | OOS `R²` (`50/50`) | Ridge `R²` | Old HGB `R²` |
|---|---:|---:|---:|---:|---:|
| **`wind_err`** | **1,264.6** | **51.3%** | +0.0191 | **+0.0205** | **−0.0436** |
| **`solar_err`** | **577.9** | **23.4%** | **+0.0441** | +0.0150 | +0.0081 |
| **`load_err`** | **416.8** | **16.9%** | +0.0983 | **+0.1074** | +0.0299 |
| `th_gap` | 64.2 | 2.6% | **+0.2221** | +0.2116 | +0.1710 |
| Oracle linear bal-law floor | 180.9 | 6.9% of Tot. Var | — | — | — |

### 3D. Top Unexploited Pre-Gate Residual Correlations (`N = 13,188`)
- **`V3 DA residual`:** `v3_da_err_lag1d_day = +0.406`, `v3_da_err_roll7_sh = +0.320`, `v3_da_err_lag1d_sh = +0.304`, `gas = +0.138`.
- **`DA_v2 residual`:** `v3_da_err_lag1d_day = +0.167`, `v2_da_err_lag1d_sh = +0.151`, `curt_kink_u20 = +0.136`.
- **`V3 Spread residual`:** `th_jump_3d = +0.067`, `th_jump_1d = +0.058`, `v2_da_err_roll7_sh = +0.056`, `day_mean_util = +0.051`, `day_wind_eq_m_da = +0.047`.
- **`V5.2 Spread residual`:** `v2_da_err_roll7_sh = +0.059`, `v3_da_err_roll7_sh = +0.057`, `u_high_40 = +0.041`, `day_mean_solar = −0.040`, `curt_kink_u20 = +0.038`.

---

## 4. Exact 549-Day Curve Verification (`2023-07..2024-12`, `FB = 0.0187`)

### 4A. Pinned V3 (`f0b3bba`, native `€4.50..€35` ladder) — The Shrinkage Paradox

| Policy | **60 MW** `FB1x` (Δ) | **60 MW** Δ`S5` / `WD` | **180 MW** `FB1x` (Δ) | **180 MW** Δ`S5` / Δ`FB2x` / `WD` | `23H2 / 24H1 / 24H2` (180 MW, k) |
|---|---:|---|---:|---|---|
| `V0_live_V3` | `+€4,192k` (0) | 0 / `−€100.5k` | `+€10,296k` (0) | 0 / 0 / `−€305.8k` | `0 / 0 / 0` |
| `V1_V3_75R25H_old` | `+€4,167k` (`−€25k`) | `+€33k` / **`−€81.2k`** | `+€10,329k` (`+€34k`) | **`+€204k`** / `+€151k` / **`−€245.5k`** | `+114 / +66 / −147` |
| `V2_V3_100Ridge` | `+€4,082k` (`−€111k`) | `−€64k` / `−€62.9k` | `+€10,077k` (`−€218k`) | `−€82k` / `−€133k` / `−€194.1k` | `+71 / +101 / −390` |
| `V3_V3_50R50H_reg` | `+€3,656k` (`−€536k`) | `−€347k` / `−€91.5k` | `+€9,073k` (`−€1,222k`) | `−€659k` / `−€851k` / `−€278.5k` | `−368 / −529 / −325` |
| `V4_V3_70R30H_reg` | `+€3,858k` (`−€335k`) | `−€186k` / `−€78.1k` | `+€9,544k` (`−€752k`) | `−€307k` / `−€456k` / `−€234.7k` | `−161 / −270 / −321` |
| **`V5_V3_DAcorr_only`** | **`+€4,311k` (`+€119k`)** | **`+€147k`** / **`−€95.0k`** | **`+€10,723k` (`+€427k`)** | **`+€512k`** / **`+€490k`** / **`−€290.8k`** | `+401 / +90 / −63` |
| `V7_V3_Clean+4feat` | `+€4,196k` (`+€4k`) | `+€150k` / `−€77.2k` | `+€10,554k` (`+€258k`) | **`+€700k`** / `+€578k` / `−€236.8k` | `+221 / −215 / +252` |
| `V8_V3_Clean+cal080` | `+€3,456k` (`−€736k`) | `−€340k` / `−€68.8k` | `+€8,806k` (`−€1,490k`) | `−€315k` / `−€735k` / `−€208.3k` | `−88 / −490 / −912` |

### 4B. V5.2 (`HybridOpt m=4.0, span=6.0`, Untrailed) — Regularization & Per-Submodel Weights Shine!

| Policy | **60 MW** `FB1x` (Δ) | **60 MW** Δ`S5` / Δ`FB2x` / `WD` | **180 MW** `FB1x` (Δ) | **180 MW** Δ`S5` / Δ`FB2x` / `WD` | `23H2 / 24H1 / 24H2` (180 MW, k) |
|---|---:|---|---:|---|---|
| `P0_V5.2_base_untr` | `+€6,625k` (0) | 0 / 0 / `−€91.0k` | `+€14,835k` (0) | 0 / 0 / `−€245.3k` | `0 / 0 / 0` |
| **`P1_V5.2_optW_untr`** | **`+€6,791k` (`+€166k`)** | **`+€241k`** / `+€185k` / **`−€74.2k`** | `+€15,239k` (`+€404k`) | `+€666k` / `+€609k` / `−€222.3k` | `−213 / +337 / +281` |
| **`P2_V5.2_optW+V3DAc`** | **`+€6,784k` (`+€158k`)** | **`+€233k`** / `+€178k` / **`−€70.9k`** | **`+€15,264k` (`+€429k`)** | **`+€694k`** / **`+€637k`** / **`−€214.0k`** | `−130 / +259 / +301` |
| `P3_50_50_V3c+V52opt` | `+€6,584k` (`−€41k`) | `+€88k` / `−€8k` / `−€80.6k` | `+€14,847k` (`+€12k`) | `+€458k` / `+€360k` / `−€247.8k` | `−242 / +156 / +97` |

*(Note: `P1/P2` lagged `P0` in `23H2` when only 6–11 months of training data existed for `min_samples_leaf=100`, then dominated across all of 2024 — `+€167k` at 60 MW and `+€560k` at 180 MW — where training history size matches live 2025 `>17,000h`.)*

---

## 5. Actionable Conclusions

1. **In V5 / V5.2 (`HybridOpt` with `1/(1−β)`):** Adopt **regularized HGB (`lr=0.03, leaves=12, min_leaf=100, l2=30`)** with **per-submodel weights (`80R/20H` on `load_err` and `wind_err`, `50/50` on `solar_err` and `th_gap`)** — zero new features, zero API calls, `+16.4%` higher OOS `R²`, `+€560k` in 2024 at 180 MW, `+€694k` `S5`, and `−13%` to `−22%` smaller worst-day loss.
2. **In pinned `f0b3bba` V3 (`β = 0`):** Do **NOT** regularize HGB or shrink `pred_sp` without also changing the ladder/β; if keeping pinned V3 live, the cleanest zero-feature forecast upgrade is **PIT `D−1..D−7` DA residual correction** (verify on live 2025 drift first).
3. **Next high-leverage research targets revealed by the audit:**
   - Test adding `v3_da_err_roll7_sh` (7-day same-hour DA residual, `r = +0.059` with V5.2 spread residuals) and `util`-regime bias-correction / hinge terms (`0.20–0.30` and `>= 0.48`) to V5.2.
   - Because **`wind_err` alone is `51.3%` of all remaining spread MSE**, any further genuine forecasting leap must come from better wind-error modeling (e.g., 15-minute wind ramp/volatility features from `get_forecasts()` routed into `wind_err` with `80R/20H`).
