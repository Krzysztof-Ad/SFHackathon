# V5.2 `th_gap` Synergy (`th_jump` vs. `thermal_notices`), Surgical `solar_err`, and 366-Day Validation of Capped V5 Shifts on Native V3

**Date:** 2026-11-29  
**Author:** kjanuszkiewicz1804 (Osoba 1)  
**Scope:** Strictly point-in-time (`gate_utc = D−1 12:00 UTC`) 12-month rolling monthly OOS evaluation across full 2024 exact `day_ahead_curves` (`N = 8,772` settled hours, v0.4.9 archive, `FB = 0.01843 €/MWh/MW`) at **60 MW (Phase 3)** and **180 MW (Phase 4)**. Resolves three urgent pre-Phase-4 questions: (1) whether zero-API `th_jump_1d/2d/3d` and API-cached `thermal_notices` are additive or redundant in `th_gap`; (2) whether surgical cloud/provider features improve `solar_err`; and (3) how Krzysztof's leading live challenger (`native V3 + ±€5/MWh capped shift toward V5`, [[midnight-60mw]]) scales across 366 days, wider caps (`±€10 / ±€15`), and an upgraded zero-API `V5.2` center.  
**Related notes:** [[v5-surgical-submodel-routing]], [[midnight-60mw]], [[one-sided-v3-tightening-validation]], [[synoptic-day-profile-and-phase-shift]]

---

## Executive Summary

1. **Ponytail win in `th_gap`: zero-API `th_jump_1d/2d/3d` captures `93–100%` of `thermal_notices` alone — no `get_outage_notices()` cache required before Phase 4.**
   - On `V5_base`, routing 4 zero-API `thermal_announced_mw` jump features (`th_jump_1d/2d/3d`, `th_drop_1d`) strictly into `th_gap` more than doubles `th_gap` OOS `R²` (`+0.1048 → +0.2194`, `MAE 585 → 547 MW`) and adds **`+€100.7k` at 60 MW** / **`+€278.8k` at 180 MW** (`FB1x`, `exTop2d +€131.4k`).
   - Adding all 5 PIT `thermal_notices` features on top of `th_jump` raises `th_gap R²` slightly (`+0.2194 → +0.2416`), but adds only **`+€7.6k` at 60 MW** and **`−€7.8k` at 180 MW** on standalone `V5` (and `+€20.0k` at 60 MW / `+€62.3k` at 180 MW on top of `V5.2_0API`). Because `th_jump` requires zero extra API endpoints or SQLite schema migrations during 20–30s rounds, **use zero-API `th_jump` as the primary `th_gap` upgrade** and keep `thermal_notices` optional.
2. **Surgical `solar_err` bloat is `Not good` (`−€75.7k` at 60 MW, `−€271.5k` at 180 MW).**
   - Despite strong raw daylight correlations (`s_range_rel` `r = −0.137` with `solar_err`; `s_cf_mid_cloud` `r = +0.493` with `|solar_err|`), adding 11 collinear solar provider/cloud features to `solar_err` degraded OOS `solar_err R²` (`+0.0584 → +0.0502`), lowered `corr(sp)` (`+0.2731 → +0.2689`), and lost **`−€75.7k` (60 MW) / `−€271.5k` (180 MW, `exTop2d −€354.2k`)**. Keep `solar_err` lean on `xs_v5`.
3. **Clean zero-API `V5.2` (`th_jump` in `th_gap` + `syn_wind_kink` in `wind_err`, leaving `load_err` & `solar_err` untouched) delivers massive, broad gains:**
   - Lifts full `V5 HybridOpt` by **`+€252.2k` at 60 MW** (`exTop2d +€162.9k`, WD `−€94.3k → −€89.2k`) and **`+€604.2k` at 180 MW** (`+€11.61M → +€12.21M`, `exTop2d +€373.4k`, `S5 +€604.5k`, `FB2x +€598.1k`, WD `−€283.1k → −€277.5k`).
4. **366-day validation of Krzysztof's live-winning `capped V5 shift` on native V3: `Good` — improves BOTH P&L and Worst-Day Drawdown simultaneously!**
   - Unlike `tight14` (which *worsened* V3 worst-day loss from `−€92.0k → −€114.2k`), shifting native V3's center toward untrailed V5 by **`±€5/MWh`** lifts 60 MW `FB1x` by **`+€304.9k`** (`exTop2d +€256.3k`, all 4 quarters higher) **while cutting Worst Day by `−11.7%` (`−€92.0k → −€81.2k`)** — and at 180 MW adds **`+€686.9k`** while cutting Worst Day `−15.2%` (`−€283.9k → −€240.9k`).
   - Raising the cap to **`±€10/MWh`** and upgrading the target center to **zero-API `V5.2`** lifts native V3 by **`+€776.2k` at 60 MW** (`+€3.008M → +€3.785M`, `exTop2d +€697.7k`, `S5 +€504.9k`, WD `−€84.9k` better than native V3!) and **`+€1,848.7k` at 180 MW** (`+€7.492M → +€9.340M`, `exTop2d +€1,618.0k`, `S5 +€1.042M`, `FB2x +€1.339M`, WD `−€260.8k`).

---

## 1. Sub-Model OOS Accuracy (2024, N = 8,772)

| Sub-Model Variant | Target | OOS `R²` | OOS `r` | MAE (MW) | Combined `corr(phys)` / `corr(blended25%)` |
|---|---|---:|---:|---:|---|
| `V5_base` (`xs_v5`) | `th_gap` | +0.1048 | +0.3542 | 585.3 | `+0.2390` / `+0.2731` |
| `+th_jump` (4 zero-API features) | `th_gap` | **+0.2194** | **+0.4750** | **546.8** | `+0.2496` / `+0.2811` |
| `+notices` (5 PIT API features) | `th_gap` | +0.2348 | +0.4897 | 535.8 | `+0.2505` / `+0.2823` |
| `+BOTH` (`th_jump + notices`) | `th_gap` | +0.2416 | +0.4963 | 533.7 | `+0.2514` / `+0.2834` |
| `V5_base` (`xs_v5`) | `wind_err` | +0.0034 | +0.1696 | 1,489.1 | `+0.2390` / `+0.2731` |
| `+syn_kink` (6 zero-API features) | `wind_err` | **+0.0111** | **+0.1845** | **1,481.4** | `+0.2458` / `+0.2789` |
| `V5_base` (`xs_v5`) | `solar_err` | **+0.0584** | **+0.2527** | 703.0 | `+0.2390` / `+0.2731` |
| `+solar_surg` (11 extra features) | `solar_err` | +0.0502 | +0.2365 | 703.1 | `+0.2335` / `+0.2689` |
| **`V5.2_0API_noSol` (`th_jump + syn_kink`)** | all 4 | — | — | — | **`+0.2564` / `+0.2869`** |
| `V5.2+notices_ALL` | all 4 | — | — | — | `+0.2583` / `+0.2893` |

*(Summer daylight Jun–Aug `da_solar > 1 GW`: `solar_surg` also failed to improve `R²`, dropping `+0.0076 → +0.0065`.)*

---

## 2. Exact 2024 Curve Replay — V5.2 Surgical Ablation (`HybridOpt m=4.0, span=6.0`)

### 2A. Phase 3 — 60 MW

| Model | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Base | S5 (FB1x) | FB2x (EUR) | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `0_V5_base` | +5,323,807 | +4,929,099 | 0 | +3,016,030 | +4,534,390 | −94,294 | 0 | [+694, +1459, +1309, +1467] |
| **`1_V5+th_jump(0API)`** | +5,425,310 | **+5,029,832** | **+100,733** | +3,113,298 | +4,634,354 | −94,294 | +40,436 | [+678, +1413, +1382, +1557] |
| `2_V5+notices(API)` | +5,415,197 | +5,019,185 | +90,086 | +3,101,386 | +4,623,173 | −96,234 | +46,941 | [+720, +1427, +1336, +1536] |
| `3_V5+BOTH_th` | +5,432,882 | +5,037,383 | +108,285 | +3,122,449 | +4,641,884 | −94,622 | +48,879 | [+701, +1436, +1331, +1569] |
| `4_V5+solar_surg` | +5,248,102 | +4,853,405 | **−75,694** | +2,941,796 | +4,458,707 | −93,319 | **−105,221** | [+647, +1409, +1322, +1475] |
| `5_V5+wind_syn` | +5,481,560 | +5,088,890 | +159,791 | +3,184,163 | +4,696,220 | −89,245 | +76,474 | [+742, +1399, +1390, +1557] |
| `6_V5.2_0API_best` *(w/ solar)* | +5,529,638 | +5,134,029 | +204,930 | +3,219,562 | +4,738,420 | −90,098 | +119,007 | [+695, +1292, +1472, +1675] |
| **`7_V5.2_0API_noSol`** | +5,575,574 | **+5,181,304** | **+252,205** | **+3,270,101** | **+4,787,034** | **−89,245** | **+162,886** | [+740, +1347, +1427, +1667] |
| `8_V5.2+notices_ALL` | +5,596,071 | +5,201,347 | +272,248 | +3,287,644 | +4,806,623 | −89,245 | +178,819 | [+757, +1366, +1401, +1677] |

### 2B. Phase 4 — 180 MW

| Model | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Base | S5 (FB1x) | FB2x (EUR) | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `0_V5_base` | +14,784,358 | +11,609,103 | 0 | +6,303,760 | +8,433,848 | −283,126 | 0 | [+1359, +3506, +3147, +3598] |
| **`1_V5+th_jump(0API)`** | +15,077,026 | **+11,887,908** | **+278,804** | +6,567,307 | +8,698,789 | −283,002 | +131,407 | [+1353, +3339, +3344, +3852] |
| `2_V5+notices(API)` | +15,023,907 | +11,831,152 | +222,049 | +6,506,788 | +8,638,396 | −290,356 | +112,039 | [+1418, +3409, +3185, +3819] |
| `3_V5+BOTH_th` | +15,073,058 | +11,880,116 | +271,013 | +6,558,338 | +8,687,175 | −284,400 | +128,600 | [+1364, +3421, +3211, +3884] |
| `4_V5+solar_surg` | +14,513,057 | +11,337,613 | **−271,490** | +6,036,087 | +8,162,168 | −279,412 | **−354,179** | [+1213, +3385, +3154, +3586] |
| `5_V5+wind_syn` | +15,112,305 | +11,947,075 | +337,971 | +6,659,675 | +8,781,844 | −276,927 | +125,185 | [+1480, +3330, +3366, +3771] |
| `6_V5.2_0API_best` *(w/ solar)* | +15,240,056 | +12,053,292 | +444,189 | +6,740,406 | +8,866,528 | −279,940 | +212,952 | [+1345, +3043, +3591, +4074] |
| **`7_V5.2_0API_noSol`** | +15,394,654 | **+12,213,303** | **+604,199** | **+6,908,234** | **+9,031,951** | **−277,473** | **+373,373** | [+1479, +3189, +3490, +4056] |
| `8_V5.2+notices_ALL` | +15,462,972 | +12,275,562 | +666,459 | +6,959,200 | +9,088,151 | −276,927 | +422,731 | [+1517, +3237, +3406, +4116] |

---

## 3. Exact 2024 Curve Replay — Krzysztof's Capped V5 Shift on Native Pinned V3 (`f0b3bba`)

Exact specification from [[midnight-60mw#test-a-bounded-shift-in-v3s-price-forecast]]: keep pinned V3's ten native offsets (`€4.50..€35.00`, equal 6/18 MW rungs), and move V3's center toward untrailed `DA_v2 + clip(sp_phys / 0.45, −35, +35)` capped at `±cap` EUR/MWh.

### 3A. Phase 3 — 60 MW

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs V3 | S5 (FB1x) | FB2x (EUR) | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `C0_V3_native` | +3,160,863 | +3,008,336 | 0 | +1,941,280 | +2,855,809 | −92,019 | 0 | [+538, +709, +704, +1057] |
| **`C1_V3+V5_cap5`** *(Sep 12 live)* | +3,494,321 | +3,313,236 | **+304,900** | +2,107,540 | +3,132,152 | **−81,227** | +256,293 | [+598, +838, +812, +1065] |
| `C2_V3+V5_cap10` | +3,789,749 | +3,574,989 | +566,653 | +2,217,200 | +3,360,229 | **−67,320** | +482,479 | [+653, +968, +893, +1061] |
| `C3_V3+V5_cap15` | +4,013,775 | +3,769,033 | +760,697 | +2,287,554 | +3,524,290 | −71,077 | +643,022 | [+693, +1073, +932, +1071] |
| **`C4_V3+V5.2_0API_cap5`** | +3,607,991 | **+3,429,446** | **+421,110** | +2,236,079 | +3,250,900 | −91,281 | +376,921 | [+612, +817, +859, +1141] |
| **`C5_V3+V5.2_0API_cap10`** | +3,995,014 | **+3,784,526** | **+776,191** | **+2,446,132** | **+3,574,039** | **−84,852** | **+697,716** | [+658, +913, +1008, +1205] |
| `C6_V3+V5.2+Not_cap5` | +3,621,485 | +3,443,555 | +435,220 | +2,252,922 | +3,265,626 | −83,119 | +389,097 | [+616, +832, +844, +1151] |
| `C7_V3+V5.2+Not_cap10` | +4,035,823 | +3,826,441 | +818,105 | +2,493,677 | +3,617,060 | −73,448 | +736,283 | [+677, +941, +986, +1222] |

### 3B. Phase 4 — 180 MW

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs V3 | S5 (FB1x) | FB2x (EUR) | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `C0_V3_native` | +8,805,105 | +7,491,644 | 0 | +4,369,398 | +6,178,183 | −283,904 | 0 | [+1201, +1748, +1765, +2777] |
| **`C1_V3+V5_cap5`** *(Sep 12 live)* | +9,741,414 | +8,178,504 | **+686,860** | +4,646,272 | +6,615,593 | **−240,870** | +549,874 | [+1336, +2079, +2025, +2739] |
| `C2_V3+V5_cap10` | +10,522,838 | +8,659,889 | +1,168,245 | +4,671,190 | +6,796,939 | **−207,546** | +919,921 | [+1426, +2401, +2164, +2669] |
| `C3_V3+V5_cap15` | +11,117,713 | +8,991,483 | +1,499,840 | +4,636,099 | +6,865,254 | −219,640 | +1,158,581 | [+1485, +2639, +2222, +2645] |
| **`C4_V3+V5.2_0API_cap5`** | +10,090,216 | **+8,550,019** | **+1,058,375** | +5,053,855 | +7,009,822 | −276,681 | +934,298 | [+1393, +2015, +2178, +2963] |
| **`C5_V3+V5.2_0API_cap10`** | +11,163,637 | **+9,340,300** | **+1,848,657** | **+5,411,496** | **+7,516,963** | −260,766 | **+1,617,995** | [+1469, +2239, +2542, +3091] |
| `C6_V3+V5.2+Not_cap5` | +10,137,562 | +8,603,247 | +1,111,603 | +5,115,503 | +7,068,931 | −249,630 | +981,934 | [+1403, +2067, +2129, +3005] |
| `C7_V3+V5.2+Not_cap10` | +11,284,760 | +9,470,839 | +1,979,195 | +5,558,289 | +7,656,918 | −223,772 | +1,738,771 | [+1514, +2331, +2474, +3152] |

---

## 4. Operational Recommendations Before Phase 4 (04:00 CET)

1. **Zero-API `V5.2` is the clean standard physical engine:** Route `th_jump_1d/2d/3d` (`+ th_drop_1d`) strictly into `th_gap`, and synoptic wind phase + curtailment kink (`day_wind_eq_m_da`, `day_wind_f1_m_f3`, `wind_phase_ramp_diff`, `wind_cf × (wind_f2 − wind_f1)`, `res_ramp_3h_fwd`, `max(0, 0.20 − util)`) strictly into `wind_err`. Leave `load_err` and `solar_err` on lean `xs_v5`.
2. **Skip building a `get_outage_notices()` live API cache unless already trivial:** Zero-API `th_jump` already captures `93–100%` of the `th_gap` P&L without risking 20s-round latency or pagination edge cases.
3. **If staying on native V3 ladders in Phase 3 or early Phase 4, promote `capped V5.2_0API shift` (`±€5` → `±€10`) over `tight14`:** At `±€10`, `V3 + V5.2_0API_cap10` earns **`+€776k` (60 MW) / `+€1.85M` (180 MW)** over native V3 while *reducing* worst-day loss (`−€92k → −€85k` at 60 MW; `−€284k → −€261k` at 180 MW), decisively outperforming `tight14` on `FB1x`, `S5`, `FB2x`, and `WD`.
4. **Live 2025 caveat:** Validate `±€5` vs `±€10` cap and `V5.2_0API` center on the settled August–September 2025 60 MW curves before scaling the cap past `±€5` live.
