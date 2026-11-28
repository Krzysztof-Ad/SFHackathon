# Uncertainty-Aware Sizing, SNR-Tilted Ladders, and 180 MW Weight Profiles

**Date:** 2026-11-29  
**Author:** kjanuszkiewicz1804 (Osoba 1)  
**Scope:** Strictly point-in-time (`gate_utc = D−1 12:00 UTC`) validation of the open uncertainty-sizing and SNR-tilted ladder hypothesis from `ideas.md` (lines 31–32) on exact 2024 `day_ahead_curves` (`N = 8,772` settled hours, v0.4.9 archive, `12`-month rolling monthly OOS refits) at **60 MW (Phase 3)** and **180 MW (Phase 4)** on top of the V5 Pure Physical Architecture (`DA_v2 + 2S_day + hardened 25% trailing spread + BETA_CENTER = 0.55 + Tight Front-Loaded HybridOpt`).  
**Related notes:** [[v3-execution-and-pipeline-audit]], [[curves-balancing-and-thermal-notices]], [[v5-surgical-submodel-routing]], [[forecast-providers-and-renewables]]

---

## Executive Summary

1. **Verdict on forecaster-disagreement sizing & asymmetric side tapering (`ideas.md` lines 31–32): `Not good` on top of V5 `HybridOpt`.**
   - Although an out-of-sample uncertainty model `sigma_hat(h) = E[|spread| | x_u]` (`corr = +0.2317` with actual `|spread − pred_sp|`) and `SNR = |S_hat| / sigma_hat` strongly rank directional hit rate (`51.9% → 70.5%`) and expected value (`+€0.93 → +€25.75/MWh`), **all dynamic sizing, cap-tapering, span-scaling, and asymmetric util/dispersion side-tapering rules either lose total EUR or fail robustness (`exTop2d`) against static `HybridOpt`** at both 60 MW and 180 MW.
   - Asymmetric buy/sell tapering or widening in `high disp + extreme util` loses **`−€52k..−€62k` at 60 MW** and **`−€69k..−€84k` at 180 MW** (`exTop2d −€163k..−€197k`) because the conditional quote center `center = P_DA + S_hat / (1 − β)` already shifts asymmetrically; pushing the opposite side away forfeits profitable mean-reversion fills in Q2–Q4.
   - Pure weather-dispersion weight tilting (`disp_only_f2b`) underperforms equal weights at both 60 MW (`−€15.5k` `FB1x`) and 180 MW (`−€5.6k` `FB1x`).
2. **Critical control discovery for Phase 4 (180 MW): front-loading vs. back-loading flips under quadratic settlement feedback (`FB1x`/`FB2x`).**
   - Initially, `SNR_tilt_f2b` (front-loaded `[1.5..0.6]` at high SNR ↔ back-loaded `[0.6..1.5]` at low SNR) beat static front-loaded V5 by **`+€103.0k` at 180 MW `FB1x`** (`+€257.6k` `FB2x`, beating all 4 quarters, `exTop2d +€64.7k`).
   - However, adding the **static back-loaded control (`[0.6..1.5]`)** revealed why: holding `(m=4.0, span=6.0)` fixed, **static back-loading alone beat static front-loading at 180 MW by `+€126.0k` in `FB1x` (`exTop2d +€80.2k`, wins all 4 quarters, WD `−€283.1k → −€272.4k`) and `+€365.5k` in `FB2x`**, beating `SNR_tilt_f2b` by `+€23.0k` (`FB1x`) and `+€108.0k` (`FB2x`)!
   - **Physical mechanism:** Under quadratic self-settlement impact `FB × f²` (`FB = 0.01843 €/MWh/MW`, up to `−€3.32/MWh` at full 180 MW fill), placing 42% of 180 MW on inner rungs 1–3 (`static_front`) over-fills marginal `€8–€11` dislocations where self-impact eats the margin. Back-loading places small volume on inner rungs and deploys full 180 MW only on deeper dislocations. At **60 MW**, self-impact is `3×` smaller (`≤ €1.1/MWh`), so `static_front` still wins `C0` and edges out `static_equal` (`+€2.2k`) and `static_back` (`+€16.8k`) in `FB1x`.
   - Meanwhile, **`SNR_strong_f2b`** (`[1.8..0.4]` ↔ `[0.4..1.8]`) acts as a clean Pareto hedge if 180 MW live feedback lies between `C0` and `FB1x`: it earns `+€14.733M` in `C0` (`+€62k` above `static_back`), `+€11.726M` in `FB1x` (`+€116.6k` above `static_front`, lowest WD `−€272.0k`), and `+€8.719M` in `FB2x` (`+€284.8k` above `static_front`).

---

## 1. Experimental Setup (Strictly Point-in-Time)

- **Base forecast engine (V5 `DA_v2 + 2S_day`):** Identical 12-month rolling monthly OOS setup across 2024 (`8,772` settled hours, training mask `delivery_utc + 1h <= month_start − 12h`), `DA_v2` with PIT `D−1..D−7` residual correction, 4 `Ridge+HGB` physical sub-models (`load_err`, `wind_err`, `solar_err`, `th_gap`) mapped through the training-fold OLS balancing law, hardened `25%` trailing 24h spread (`>= 18/24` finite, `±€140/MWh` clip), and `center = P_DA + S_hat / (1 − 0.55)`.
- **Uncertainty estimator `sigma_hat(h)`:** Monthly OOS `HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=15, min_samples_leaf=80, l2_regularization=10.0)` trained on `|y_sp|` using 15 strictly pre-gate features: `w_std_4`, `w_std_clean` (forecasters 2–4 excluding DA-dominant `wind_f1`), `s_std_4`, `l_std_4`, `tot_disp_4`, `tot_disp_clean`, `tot_disp_clean × λ(util)`, `util`, `da_res`, `hour_{sin,cos}`, `doy_{sin,cos}`, `wind_cf`, `solar_cf`. Clipped to `[15, 120]` EUR/MWh.
- **Zero-leakage normalization:** All policy thresholds (`sig_med`, `disp_p70`, `disp_med`, `snr_med`, `abs_s_med`) were computed strictly inside each monthly fold from `tr_m` (for `snr_med`/`abs_s_med`: Ridge-only training proxy in Jan 2024, then expanding past-only OOS median for Feb–Dec 2024).
- **Exact clearing & impact replay:** Streamed month-by-month across `day_ahead_curves/2024-*.parquet` with exact uniform clearing, pro-rata ties, and three settlement-feedback regimes:
  - **`C0`:** exact DA curve impact, zero settlement feedback (`0.0 × f`).
  - **`FB1x`:** exact DA curve impact + physical balancing self-impact (`−0.01843 × f` €/MWh on settlement).
  - **`FB2x`:** double settlement feedback (`−0.03686 × f` €/MWh, proxy for correlated multi-team crowding).
  - **`exTop2d`:** cumulative daily `FB1x` P&L difference vs. baseline after dropping the two best relative days (fragility check).

---

## 2. OOS Uncertainty & Tail-Risk Diagnostics (2024, N = 8,772)

| Diagnostic | 2024 OOS Value |
|---|---:|
| `corr(sigma_hat, \|spread − pred_sp\|)` | **+0.2317** (mean `sigma_hat = 38.0`, actual MAE `39.2`) |
| `corr(disp_clean, \|spread − pred_sp\|)` vs. raw 4-provider | `+0.1635` vs. `+0.1783` |
| `corr(disp_clean × λ(util), \|spread − pred_sp\|)` | `+0.1623` |

### `SNR = |S_hat| / sigma_hat` Quintiles (2024 OOS)

| SNR Quintile | Dir. Hit Rate | Dir. EV (EUR/MWh) | Mean `\|err\|` | Mean `sigma_hat` |
|---|---:|---:|---:|---:|
| Q1 (`≤ 0.121`) | 51.9% | +0.93 | 41.0 | 39.9 |
| Q2 (`0.121..0.242`) | 52.7% | +2.79 | 41.6 | 40.3 |
| Q3 (`0.242..0.387`) | 58.9% | +9.10 | 38.4 | 38.9 |
| Q4 (`0.387..0.594`) | 60.1% | +14.09 | 38.2 | 37.5 |
| Q5 (`> 0.594`) | **70.5%** | **+25.75** | 37.0 | 33.2 |

### Asymmetric Tail Check (`disp_clean > p70` × `util`)

| Regime | Hours | Mean Spread | Median | p10 | p90 |
|---|---:|---:|---:|---:|---:|
| `Low util < 0.22 + High disp` | 444 | −8.06 | −11.67 | −93.4 | +77.5 |
| `High util > 0.46 + High disp` | 440 | +9.37 | +13.79 | −60.7 | +80.2 |
| `Mid util + High disp` | 1,748 | −4.87 | −6.06 | −81.9 | +71.9 |
| `Low/Mid disp (all util)` | 6,140 | −0.55 | +1.67 | −60.3 | +55.6 |

Both the SNR gradient (`27×` EV ratio from Q1 to Q5) and the asymmetric spread skew (`−8.1` vs. `+9.4` EUR/MWh) are real in OOS data — yet translating them naively into bid sizing or asymmetric side tapering fails once conditional limit quoting is simulated on real curves.

---

## 3. Exact 2024 Curve Replay — Uncertainty & Asymmetric Policies

Baseline `0_HybridOpt_V5_base`: `m=4.0, span=6.0, power=1.25, slope_k=5.0`, front-loaded weights `[1.5, 1.4, 1.3, 1.15, 1.0, 0.9, 0.8, 0.7, 0.65, 0.6]`.

### Phase 3 — 60 MW

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Base | FB2x (EUR) | EUR/MWh | MWh | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `0_HybridOpt_V5_base` | +5,323,807 | **+4,929,099** | 0 | +4,534,390 | +12.88 | 382,614 | −94,294 | 0 | [+694, +1459, +1309, +1467] |
| `1_HybridOpt_equal_w` | +5,306,659 | +4,926,940 | −2,159 | +4,547,221 | +13.29 | 370,712 | −91,799 | −12,021 | [+704, +1457, +1304, +1463] |
| `2_SNR_tilt_weights` | +5,298,995 | +4,923,967 | −5,131 | +4,548,940 | +13.45 | 366,064 | −91,280 | −18,801 | [+705, +1457, +1302, +1460] |
| `3_SNR_tilt_mild` | +5,319,517 | +4,933,414 | +4,315 | +4,547,310 | +13.13 | 375,632 | −92,746 | −2,820 | [+700, +1459, +1310, +1465] |
| `4_SNR_span_scale` | +5,295,599 | +4,922,513 | −6,585 | +4,549,428 | +13.39 | 367,734 | −88,955 | −28,293 | [+701, +1452, +1291, +1479] |
| `5_sigma_margin_span` | +5,330,584 | +4,940,206 | +11,107 | +4,549,828 | +13.01 | 379,713 | −91,276 | **−14,323** | [+701, +1471, +1281, +1488] |
| `6_SNR_cap_taper` | +5,260,328 | +4,886,840 | −42,259 | +4,513,352 | +13.38 | 365,142 | −92,259 | −72,031 | [+695, +1440, +1286, +1466] |
| `7_Asym_tail_taper` | +5,247,014 | +4,867,197 | **−61,902** | +4,487,380 | +13.05 | 373,008 | −94,294 | −104,367 | [+732, +1404, +1286, +1445] |
| `8_Asym_tail_widen` | +5,261,584 | +4,876,834 | **−52,265** | +4,492,084 | +13.03 | 374,407 | −94,294 | −81,973 | [+735, +1425, +1286, +1431] |
| `9_SNR_high_boost_m3` | +5,250,239 | +4,875,066 | −54,033 | +4,499,893 | +13.53 | 360,328 | −91,051 | −83,876 | [+692, +1432, +1292, +1459] |
| `10_SNR_high_boost_only` | +5,324,406 | +4,928,561 | −538 | +4,532,716 | +12.86 | 383,266 | −94,294 | −2,622 | [+693, +1460, +1307, +1469] |
| `11_Combo_SNR_mild+AsymW` | +5,260,233 | +4,883,607 | −45,491 | +4,506,982 | +13.28 | 367,827 | −92,746 | −75,169 | [+738, +1427, +1288, +1431] |

### Phase 4 — 180 MW

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Base | FB2x (EUR) | EUR/MWh | MWh | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `0_HybridOpt_V5_base` | +14,784,358 | +11,609,103 | 0 | +8,433,848 | +10.94 | 1,061,069 | −283,126 | 0 | [+1359, +3506, +3147, +3598] |
| `1_HybridOpt_equal_w` | +14,717,530 | +11,669,488 | +60,385 | +8,621,446 | +11.36 | 1,027,110 | −277,344 | +31,986 | [+1408, +3513, +3149, +3599] |
| `2_SNR_tilt_weights` | +14,732,757 | **+11,712,079** | **+102,976** | **+8,691,401** | +11.52 | 1,016,936 | −272,975 | **+64,652** | [+1405, +3525, +3150, +3632] |
| `3_SNR_tilt_mild` | +14,719,673 | +11,609,701 | +598 | +8,499,729 | +11.13 | 1,043,025 | −279,584 | −16,828 | [+1369, +3503, +3139, +3599] |
| `4_SNR_span_scale` | +14,674,650 | +11,618,046 | +8,942 | +8,561,441 | +11.27 | 1,031,196 | −272,728 | −37,624 | [+1378, +3509, +3081, +3650] |
| `5_sigma_margin_span` | +14,739,001 | +11,602,951 | −6,152 | +8,466,902 | +11.03 | 1,051,967 | −276,367 | −60,234 | [+1391, +3506, +3045, +3662] |
| `6_SNR_cap_taper` | +14,691,250 | +11,627,008 | +17,905 | +8,562,767 | +11.32 | 1,027,533 | −280,805 | −63,401 | [+1369, +3531, +3119, +3608] |
| `7_Asym_tail_taper` | +14,603,300 | +11,540,432 | **−68,671** | +8,477,564 | +11.13 | 1,036,570 | −283,126 | −196,611 | [+1483, +3376, +3115, +3566] |
| `8_Asym_tail_widen` | +14,619,415 | +11,524,995 | **−84,108** | +8,430,574 | +11.10 | 1,038,064 | −283,126 | −163,430 | [+1480, +3415, +3101, +3529] |
| `9_SNR_high_boost_m3` | +14,642,564 | +11,566,069 | −43,034 | +8,489,574 | +11.41 | 1,013,637 | −278,160 | −118,335 | [+1365, +3480, +3113, +3608] |
| `10_SNR_high_boost_only` | +14,780,005 | +11,584,443 | −24,660 | +8,388,882 | +10.88 | 1,064,943 | −283,126 | −32,125 | [+1351, +3500, +3136, +3598] |
| `11_Combo_SNR_mild+AsymW` | +14,555,626 | +11,523,183 | −85,920 | +8,490,740 | +11.29 | 1,020,988 | −279,584 | −160,955 | [+1476, +3415, +3094, +3538] |

---

## 4. Decisive Control Ablation: Static Back-Loading vs. `SNR` vs. `|S_hat|` vs. `disp_clean`

To test whether `2_SNR_tilt_weights` (`+€103.0k` at 180 MW `FB1x`) gained from dynamic uncertainty tilting or simply from shifting volume toward outer rungs under quadratic impact, we ran a dedicated control suite comparing static front (`[1.5..0.6]`), static equal (`[1..1]`), static back (`[0.6..1.5]`), `SNR = |S_hat|/sigma_hat`, `|S_hat|`-only, and `disp_clean`-only, plus a check on the wide V3 `±8..±70` ladder.

### Phase 3 — 60 MW Controls

| Policy | C0 (EUR) | FB1x (EUR) | Δ vs Front | Δ vs Back | FB2x (EUR) | MWh | WD (FB1x) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `0_V5_static_front` | **+5,323,807** | **+4,929,099** | 0 | +16,838 | +4,534,390 | 382,614 | −94,294 |
| `1_V5_static_equal` | +5,306,659 | +4,926,940 | −2,159 | +14,680 | +4,547,221 | 370,712 | −91,799 |
| `2_V5_static_back` | +5,279,194 | +4,912,260 | −16,838 | 0 | +4,545,326 | 358,797 | −89,793 |
| `3_V5_SNR_tilt_f2b` | +5,298,995 | +4,923,967 | −5,131 | +11,707 | +4,548,940 | 366,064 | −91,280 |
| `4_V5_Shat_only_f2b` | +5,297,980 | +4,923,496 | −5,603 | +11,235 | +4,549,011 | 365,594 | −91,552 |
| `5_V5_disp_only_f2b` | +5,289,483 | +4,911,417 | −17,682 | −844 | +4,533,350 | 369,410 | −91,561 |
| `6_V5_SNR_strong_f2b` | +5,294,355 | +4,921,503 | −7,596 | +9,243 | +4,548,651 | 363,784 | −90,607 |
| `8_V5_SNR_tilt_fixed_q` | +5,298,929 | +4,924,742 | −4,357 | +12,482 | **+4,550,555** | 365,223 | −90,550 |
| `9_V3wide_equal` | +3,820,062 | +3,676,494 | −1,252,605 | −1,235,766 | +3,532,926 | 206,305 | −70,366 |
| `10_V3wide_SNR_f2b` | +4,002,201 | +3,842,911 | −1,086,188 | −1,069,349 | +3,683,620 | 214,584 | −70,881 |

### Phase 4 — 180 MW Controls

| Policy | C0 (EUR) | FB1x (EUR) | Δ vs Front | Δ vs Back | FB2x (EUR) | EUR/MWh | MWh | WD (FB1x) | ex2d vs F | ex2d vs B | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `0_V5_static_front` | **+14,784,358** | +11,609,103 | 0 | −126,007 | +8,433,848 | +10.94 | 1,061,069 | −283,126 | 0 | −166,681 | [+1359, +3506, +3147, +3598] |
| `1_V5_static_equal` | +14,717,530 | +11,669,488 | +60,385 | −65,622 | +8,621,446 | +11.36 | 1,027,110 | −277,344 | +31,986 | −87,999 | [+1408, +3513, +3149, +3599] |
| `2_V5_static_back` | +14,670,849 | **+11,735,110** | **+126,007** | 0 | **+8,799,370** | **+11.83** | 991,881 | −272,358 | **+80,183** | 0 | [+1436, +3514, +3161, +3623] |
| `3_V5_SNR_tilt_f2b` | +14,732,757 | +11,712,079 | +102,976 | −23,031 | +8,691,401 | +11.52 | 1,016,936 | −272,975 | +64,652 | −38,930 | [+1405, +3525, +3150, +3632] |
| `4_V5_Shat_only_f2b` | +14,707,048 | +11,692,320 | +83,216 | −42,790 | +8,677,591 | +11.51 | 1,015,443 | −273,883 | +50,853 | −60,021 | [+1408, +3512, +3153, +3619] |
| `5_V5_disp_only_f2b` | +14,696,618 | +11,663,886 | +54,783 | −71,224 | +8,631,154 | +11.40 | 1,022,838 | −273,936 | +13,842 | −94,159 | [+1407, +3508, +3125, +3623] |
| `6_V5_SNR_strong_f2b` | +14,732,696 | +11,725,659 | +116,556 | −9,451 | +8,718,621 | +11.59 | 1,011,515 | **−271,972** | +74,145 | −22,197 | [+1416, +3539, +3142, +3630] |
| `7_V5_Shat_strong_f2b` | +14,710,321 | +11,713,452 | +104,349 | −21,658 | +8,716,583 | +11.61 | 1,008,895 | −273,968 | +62,220 | −37,703 | [+1409, +3520, +3167, +3618] |
| `8_V5_SNR_tilt_fixed_q` | +14,700,153 | +11,694,124 | +85,021 | −40,986 | +8,688,095 | +11.56 | 1,011,213 | −272,975 | +37,359 | −54,834 | [+1416, +3516, +3140, +3621] |
| `9_V3wide_equal` | +10,928,088 | +9,665,300 | −1,943,803 | −2,069,809 | +8,402,513 | +15.82 | 611,058 | −218,298 | −2,165,658 | −2,266,133 | [+1446, +2881, +2375, +2963] |
| `10_V3wide_SNR_f2b` | +11,453,796 | +10,047,731 | −1,561,372 | −1,687,378 | +8,641,667 | +15.78 | 636,658 | −220,508 | −1,787,728 | −1,870,721 | [+1479, +2944, +2513, +3112] |

---

## 5. Key Takeaways & Live Verification Caveats

1. **Do NOT deploy uncertainty-based cap tapering, `sigma_hat` span/margin scaling, or asymmetric util/dispersion side tapering.** Every variant either loses EUR directly or collapses after removing 2 days (`exTop2d`).
2. **Why `V3wide_SNR_f2b` gained `+€166k` (60 MW) / `+€382k` (180 MW) over `V3wide_equal`:** Not because of uncertainty modeling — on the overly wide `±8..±70` ladder, `SNR_f2b` had average `alpha > 0.5`, simply pulling volume inward off dead `±54..±70` rungs. Tightening the ladder to `HybridOpt` captures `5×`–`7×` more EUR (`+€1.09M` at 60 MW, `+€1.66M` at 180 MW).
3. **Actionable Phase 4 (180 MW) hypothesis to verify on live 2025 data before 04:00 CET:** The earlier `Tight Front-Loaded HybridOpt` check (`ideas.md` line 21) varied `(m=5, span=8) → (m=4, span=6)` and front-loaded weights simultaneously. Holding `(m=4, span=6)` fixed on exact 2024 curves, **front-loading wins at 60 MW (`+€2.2k` vs equal, `+€16.8k` vs back-loaded), whereas at 180 MW under physical balancing feedback `FB1x`, equal (`+€60.4k`) and back-loaded `[0.6..1.5]` (`+€126.0k`, `exTop2d +€80.2k`, all 4 quarters higher, `+€365.5k` under `FB2x`) decisively beat front-loading.**
4. **Live 2025 caveat:** Zero-team 2024 curves assume `FB = 0.01843 €/MWh/MW` and no competing two-sided liquidity. Because rival teams partially flatten mid-stack curves on live (reducing `DA` impact) while correlated virtual flows can amplify settlement impact (`FB1x–FB2x`), test `static_front` vs `static_equal` vs `static_back` (holding `m=4, span=6` fixed) on the settled 60 MW midnight rounds and live 2025 replay before locking Phase 4 weights.
