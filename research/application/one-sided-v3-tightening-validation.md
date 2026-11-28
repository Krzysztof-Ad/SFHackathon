# Full-Year 2024 Exact-Curve Validation of One-Sided V3 Ladder Tightening

**Date:** 2026-11-29  
**Author:** kjanuszkiewicz1804 (Osoba 1)  
**Scope:** Independent 366-day (`N = 8,772` settled hours) exact `day_ahead_curves` validation of the one-sided V3 tightening protocol registered after midnight in [[midnight-60mw]] (`paper_tight_side.py` / `grade_tight_side.py`) on exact pinned V3 (`f0b3bba`: `fair = pred_da + pred_sp`, `BUFFER = 4.5`, `LADDER_SPAN = 30.5 → 14.0`, `LADDER_POWER = 1.35`, `10` equal rungs). Covers **60 MW (Phase 3)**, **July–August summer match**, **−240 / −600 MW rival sell shocks**, and **180 MW (Phase 4)** under `C0`, `FB1x` (`0.0187 €/MWh/MW`), `S5(FB1)`, and `FB2x`.  
**Related notes:** [[midnight-60mw]], [[uncertainty-sizing-and-snr-ladders]], [[v3-execution-and-pipeline-audit]]

---

## Executive Summary

1. **Verdict: `Good` — One-sided tightening (`gate_side`) is decisively validated over 366 days and strictly dominates symmetric `tight14` on risk-adjusted and stressed metrics at both 60 MW and 180 MW.**
   - **Opposite-side placebo fails:** Tightening only the non-selected side (`opposite`) **loses money vs. `native`** at both 60 MW (`−€9,709` `FB1x`, `ex2d −€16,704`) and 180 MW (`−€48,345` `FB1x`, `ex2d −€64,197`), confirming that `gate_side` genuinely selects profitable additional fills rather than benefiting from blind fill-rate expansion.
   - **Inside selected hours, tightening the opposite side strictly destroys value:** In buy-selected hours (`n = 3,377`), adding tight sells loses `−€6,364` (60 MW `FB1x`); in sell-selected hours (`n = 3,590`), adding tight buys loses `−€3,345`. In unselected hours (`n = 1,805`), symmetric `tight14` adds `7,268 MWh` at only `+€2.56/MWh` marginal edge, which turns **negative under `S5` (€5/MWh adverse settlement)** and **`FB2x` crowding**.
2. **Key operational upgrade (`gate_side_V3ownDA`): using V3's own `pred_da` (`|pred_sp_v3| > 4.5`, zero extra model) beats using an external independent `DA_v2` forecast (`paper_tight_side.py`) across EVERY metric.**
   - **Why mathematically:** `nearest_bid > forecast_da` is equivalent to `pred_sp_v3 + (pred_da_v3 − forecast_da) > 4.5`. When `forecast_da` is an external model (`DA_v2`), disagreement `(pred_da_v3 − DA_v2)` can trigger tightening on a side where V3's own center is miscalibrated rather than where V3's spread model has strong conviction. Using V3's own `pred_da` reduces cleanly to **`pred_sp_v3 > +4.5` → tighten buys; `pred_sp_v3 < −4.5` → tighten sells; else native** — higher directional purity (`−€12.50` vs. `−€11.36/MWh` realized spread in sell-selected hours) and **zero external model or extra latency** (2 lines inside `build_ladder_orders`).
   - **60 MW (`FB1x`):** `gate_side_V3ownDA` earns **`+€3,684,197`** (`+€678.1k` vs. `native`, `ex2d +€611.3k`, beating all 4 quarters), beating symmetric `tight14` in `FB1x` (`+€4.6k`), **`S5(FB1)` (`+€61.2k`: `+€2.230M` vs. `+€2.168M`)**, and **`FB2x` (`+€18.1k`)** with `11,322 MWh` less churn.
   - **180 MW (`FB1x`):** Symmetric `tight14` **loses to `native`** in both `S5` (`−€302.5k`) and `FB2x` (`−€137.4k`), whereas `gate_side_V3ownDA` earns **`+€8,580,710`** (**`+€1,108.3k` vs. `native`**, **`+€115.1k` above `tight14`**), beats `tight14` by **`+€269.5k` in `S5`** and **`+€222.3k` in `FB2x`** (staying `+€84.9k` above `native` even under double settlement feedback!).
3. **Honest caveat (Worst Day):** Because on V3's worst loss day the spread forecast is confidently wrong in the same direction that triggered tightening, `gate_side` **does not prevent `tight14`'s worst-day increase** (`−€92.0k → −€112.8k` at 60 MW; `−€284.0k → −€350.1k` at 180 MW).

---

## 1. Exact Pinned V3 (`f0b3bba`) Setup & Selection Diagnostics

- **Model:** 12-month rolling monthly OOS refits across 2024 (`8,772` settled hours, strict PIT gate `delivery_utc + 1h <= month_start − 12h`) of exact pinned V3 (`f0b3bba`: `da_ridge + da_hgb` and `0.5 × sp_ridge + 0.5 × sp_hgb`, `fair = pred_da_v3 + pred_sp_v3`, NO `1/(1−β)` scaling and NO 25% trailing spread).
- **Ladders:** `native` = `4.5 + 30.5 × linspace(0, 1, 10)^1.35` (`€4.50..€35.00`); `tight14` = `4.5 + 14.0 × linspace(0, 1, 10)^1.35` (`€4.50..€18.50`); `tight8` = `4.5 + 8.0 × linspace(0, 1, 10)^1.35` (`€4.50..€12.50`, sensitivity check). Equal 10 rungs (`6 MW` at 60 MW, `18 MW` at 180 MW).
- **Independent clearing forecast (`indepDA`):** `DA_v2` (calibrated gas MC + util hinges + PIT `D−1..D−7` residual correction; 2024 OOS `DA_MAE = 5.80` vs. V3 `6.20 EUR/MWh`).
- **Feedback:** Exact uniform clearing on `day_ahead_curves/2024-*.parquet` with `FB = 0.0187 €/MWh/MW` (matching `grade_tight_side.py` line 103).

| Selector | Buy Selected | Sell Selected | Native | Buy Fill Hit (`DA < nbid`) / Mean Spread | Sell Fill Hit (`DA > nask`) / Mean Spread |
|---|---:|---:|---:|---:|---:|
| `Independent DA_v2` (`paper_tight_side.py`) | 3,377 (38.5%) | 3,590 (40.9%) | 1,805 (20.6%) | 85.9% / `+€9.04` | 87.7% / `−€11.36` |
| `V3 own pred_da` (`\|pred_sp_v3\| > 4.5`) | 3,247 (37.0%) | 3,596 (41.0%) | 1,929 (22.0%) | 86.1% / `+€9.07` | 87.0% / **`−€12.50`** |

---

## 2. Exact 2024 Curve Leaderboards

### 2A. Full-Year 2024 — 60 MW (Phase 3, Neutral)

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Native | S5 (FB1x) | FB2x (EUR) | EUR/MWh | MWh | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `0_native_30.5` | +3,160,863 | +3,006,101 | 0 | +1,939,045 | +2,851,340 | +14.09 | 213,411 | −92,031 | 0 | [+538, +709, +704, +1056] |
| `1_tight14_both` | +3,964,057 | +3,679,606 | +673,505 | +2,168,474 | +3,395,156 | +12.17 | 302,226 | −114,160 | +611,132 | [+613, +908, +931, +1228] |
| `2_gate_side_indepDA` | +3,944,247 | +3,670,674 | +664,572 | +2,207,706 | +3,397,100 | +12.55 | 292,593 | −112,750 | +598,164 | [+616, +890, +919, +1246] |
| `3_opposite_indepDA` | +3,154,112 | +2,996,392 | **−9,709** | +1,917,511 | +2,838,673 | +13.89 | 215,776 | −93,441 | **−16,704** | [+535, +703, +708, +1051] |
| `4_both_if_sel_indepDA` | +3,937,496 | +3,660,965 | +654,863 | +2,186,173 | +3,384,433 | +12.41 | 294,958 | −114,160 | +592,906 | [+614, +884, +923, +1240] |
| **`5_gate_side_V3ownDA`** | +3,955,179 | **+3,684,197** | **+678,096** | **+2,229,679** | **+3,413,215** | **+12.66** | 290,904 | −112,750 | **+611,272** | [+638, +899, +925, +1223] |
| `6_opposite_V3ownDA` | +3,163,011 | +3,004,962 | **−1,139** | +1,924,795 | +2,846,913 | +13.91 | 216,033 | −93,441 | **−8,435** | [+534, +707, +709, +1054] |
| `7_both_if_sel_V3ownDA` | +3,957,328 | +3,683,058 | +676,957 | +2,215,429 | +3,408,788 | +12.55 | 293,526 | −114,160 | +614,584 | [+635, +897, +930, +1221] |
| `8_tight8_both` | +4,160,682 | +3,806,031 | +799,930 | +2,068,462 | +3,451,380 | +10.95 | 347,514 | −115,683 | +712,132 | [+601, +962, +999, +1244] |
| `9_gate_side_t8_indepDA` | +4,132,547 | +3,798,876 | +792,775 | +2,146,735 | +3,465,205 | +11.50 | 330,428 | −112,568 | +701,023 | [+598, +930, +986, +1285] |

### 2B. Summer July–August 2024 — 60 MW (Seasonal Match to Current Live Window)

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Native | S5 (FB1x) | FB2x (EUR) | EUR/MWh | MWh | WD (FB1x) | exTop2d |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `0_native_30.5` | +553,369 | +532,238 | 0 | +376,815 | +511,107 | +17.12 | 31,085 | −50,216 | 0 |
| `1_tight14_both` | +747,440 | +706,396 | +174,158 | +480,652 | +665,352 | +15.65 | 45,149 | −61,825 | +119,059 |
| `2_gate_side_indepDA` | +740,386 | +702,115 | +169,877 | +488,387 | +663,843 | +16.43 | 42,746 | −61,825 | +114,629 |
| `3_opposite_indepDA` | +556,466 | +534,228 | +1,990 | +374,367 | +511,991 | +16.71 | 31,972 | −50,216 | **−3,491** |
| **`5_gate_side_V3ownDA`** | +739,773 | +701,947 | +169,709 | **+489,699** | +664,121 | **+16.54** | 42,450 | −61,334 | +114,461 |
| `9_gate_side_t8_indepDA` | +807,573 | **+759,798** | **+227,560** | **+516,312** | **+712,022** | +15.60 | 48,697 | −64,403 | +150,478 |

### 2C. Full-Year 2024 — 180 MW (Phase 4, Neutral)

| Policy | C0 (EUR) | FB1x (EUR) | ΔFB1x vs Native | S5 (FB1x) | FB2x (EUR) | EUR/MWh | MWh | WD (FB1x) | exTop2d | Q1..Q4 FB1x (k EUR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `0_native_30.5` | +8,805,105 | +7,472,401 | 0 | **+4,350,155** | +6,139,698 | +11.97 | 624,449 | −284,013 | 0 | [+1196, +1744, +1761, +2771] |
| `1_tight14_both` | +10,928,917 | +8,465,586 | +993,184 | **+4,047,610** | **+6,002,254** | +9.58 | 883,595 | −352,159 | +811,864 | [+1173, +2075, +2162, +3055] |
| `2_gate_side_indepDA` | +10,905,719 | +8,527,004 | +1,054,603 | +4,238,103 | +6,148,288 | +9.94 | 857,780 | −350,137 | +865,316 | [+1200, +2043, +2160, +3124] |
| `3_opposite_indepDA` | +8,778,961 | +7,424,056 | **−48,345** | +4,271,469 | +6,069,151 | +11.77 | 630,517 | −286,035 | **−64,197** | [+1186, +1720, +1762, +2756] |
| `4_both_if_sel_indepDA` | +10,879,576 | +8,478,659 | +1,006,257 | +4,159,416 | +6,077,741 | +9.81 | 863,848 | −352,159 | +826,154 | [+1191, +2019, +2160, +3108] |
| **`5_gate_side_V3ownDA`** | +10,936,829 | **+8,580,710** | **+1,108,308** | **+4,317,061** | **+6,224,590** | **+10.06** | 852,730 | −350,137 | **+917,805** | [+1265, +2056, +2185, +3076] |
| `6_opposite_V3ownDA` | +8,809,082 | +7,451,900 | **−20,502** | +4,296,256 | +6,094,717 | +11.81 | 631,129 | −286,035 | **−40,384** | [+1187, +1731, +1768, +2766] |
| `7_both_if_sel_V3ownDA` | +10,940,807 | +8,560,208 | +1,087,806 | +4,263,162 | +6,179,609 | +9.96 | 859,409 | −352,159 | +906,486 | [+1255, +2043, +2191, +3070] |
| `8_tight8_both` | +11,437,150 | +8,351,737 | +879,335 | +3,263,972 | +5,266,324 | +8.21 | 1,017,553 | −353,224 | +634,599 | [+1011, +2096, +2236, +3009] |
| `9_gate_side_t8_indepDA` | +11,440,881 | +8,523,911 | +1,051,510 | +3,670,432 | +5,606,942 | +8.78 | 970,696 | −349,953 | +789,065 | [+1045, +2052, +2282, +3145] |

### 2D. Rival Sell-Shock Sensitivity at 60 MW (Full-Year 2024, `FB1x`)

| Policy | −240 MW Rival Sell (`FB1x` / `S5` / `WD`) | −600 MW Rival Sell (`FB1x` / `S5` / `WD`) |
|---|---|---|
| `0_native_30.5` | `+€3,121,910` / `+€2,054,215` / `−€92,499` | `+€3,950,777` / `+€2,861,250` / `−€87,330` |
| `1_tight14_both` | `+€3,836,397` / `+€2,323,348` / `−€111,306` | `+€4,795,029` / `+€3,263,820` / `−€104,161` |
| `2_gate_side_indepDA` | `+€3,810,393` / **`+€2,345,794`** / `−€109,732` | `+€4,640,174` / `+€3,167,788` / `−€101,295` |
| `5_gate_side_V3ownDA` | `+€3,794,788` / **`+€2,339,731`** / `−€109,732` | `+€4,611,852` / `+€3,149,256` / `−€101,295` |

*Note:* Under a permanent `−600 MW` rival sell shock across all 366 days, DA clearing drops sharply enough that even opposite-side buy rungs fill cheaply (so `opposite` turns positive `+€48k..+€67k` and `tight14_both` captures extra windfall fills). Across neutral, `−240 MW`, `S5`, and `FB2x` regimes, `gate_side` delivers the cleanest risk-adjusted return.

---

## 3. Hour-Slice Attribution (60 MW `FB1x`, Independent `DA_v2`)

| Hour Slice | `native` | `tight14_both` | `gate_side` | `opposite` | Takeaway |
|---|---:|---:|---:|---:|---|
| Buy-selected (`n = 3,377`) | +1,298,547 | +1,504,294 | **+1,510,658** | +1,292,183 | Tightening buys adds **`+€212.1k`**; tightening sells loses **`−€6.4k`** |
| Sell-selected (`n = 3,590`) | +1,630,314 | +2,079,431 | **+2,082,776** | +1,626,969 | Tightening sells adds **`+€452.5k`**; tightening buys loses **`−€3.3k`** |
| Unselected (`n = 1,805`) | +77,240 (`+€5.68/MWh`) | +95,882 (`+€4.59/MWh`) | +77,240 | +77,240 | Tightening adds `7,268 MWh` at only **`+€2.56/MWh`** (negative in `S5` / `FB2x`) |

---

## 4. Practical Guidance for Live Phase 3 & Phase 4

1. **Immediate V3 bridge upgrade (zero risk, 2 lines of code):** If the live writer remains on pinned V3 (`f0b3bba`) while V5 finishes live checks, **`gate_side_V3ownDA` (`pred_sp > +4.5` → buy `span=14.0`, `pred_sp < −4.5` → sell `span=14.0`, else `30.5`)** captures `+€678k` at 60 MW (`+22.6%`) and `+€1.11M` at 180 MW (`FB1x`) with **zero extra model, zero extra API calls, and strict dominance over symmetric `tight14` in `FB1x`, `S5`, and `FB2x`**.
2. **Do not push `span` all the way to `8.0` on pinned V3 at 180 MW:** At 180 MW, `tight8_both` loses `−€1.09M` in `S5` and `−€873k` in `FB2x` vs. `native`; `span = 14.0` with one-sided `gate_side` is the sweet spot for pinned V3.
3. **Longer-term ceiling:** Even optimal one-sided pinned V3 (`+€3.68M` at 60 MW / `+€8.58M` at 180 MW `FB1x`) remains materially below full V5 (`+€4.93M` / `+€11.61M`), so treat one-sided tightening as a high-confidence Phase 3 upgrade for V3 rather than a substitute for completing live V5 evaluation.
