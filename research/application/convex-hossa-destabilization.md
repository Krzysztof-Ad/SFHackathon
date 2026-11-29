# High-Convexity "Hossa" Destabilization: Deadzone Conviction, Same-Sign Trend Confirmation, and Counter-Trend Pull-Back

**Date:** 2026-11-29  
**Author:** kjanuszkiewicz1804 (Osoba 1)  
**Scope:** Strictly point-in-time (`gate_utc = D−1 12:00 UTC`) 549-day exact `day_ahead_curves` evaluation (`2023-07..2024-12`, `13,188` settled hours, 18 rolling monthly OOS folds, `FB = 0.0187 €/MWh/MW`) of three deliberate high-convexity ("hossa") destabilization rules against both **exact pinned V3 (`f0b3bba`)** and **untrailed `V5.2_optW` (`HybridOpt`)**, benchmarked directly against blind flat `BUFFER = 2.0` controls at **60 MW (Phase 3)** and **180 MW (Phase 4)**, with day-level attribution across **Hossa (`daily mean spread > +€10`, `227d`)**, **Flat (`−€10..+€10`, `128d`)**, and **Bear (`< −€10`, `194d`)** regimes.  
**Related notes:** [[forecast-accuracy-audit-and-regularization]], [[v3-vulnerability-and-shift-decomposition]], [[top-three-public-returns]], [[midnight-60mw]]

---

## Executive Summary

1. **Blind flat `BUFFER` reduction fails under stress — selective high-convexity destabilization crushes it.**
   - Lowering `BUFFER` uniformly (`4.5 → 2.0` on pinned V3; `4.0 → 2.0` on `V5.2`) loses money in `S5` (`−€39k` at 60 MW / **`−€464k` at 180 MW** on V3; **`−€109k` / `−€795k`** on `V5.2`) and `FB2x` (`−€55k` / `−€450k` at 180 MW) because it expands volume blindly on noisy flat hours.
2. **Standout winner — Idea 2 (`Same-Sign Trend-Confirmation Accelerator`): `Good` on BOTH pinned V3 and `V5.2_optW`, at BOTH 60 MW and 180 MW, in ALL THREE half-years!**
   - **Rule (zero new features, zero API calls):** Compute strictly PIT `pregate_sp = mean(settled spreads in [gate − 24h, gate])` (`>= 18/24` finite, `±€140` clip). **ONLY** when `sign(pregate_sp) == sign(S_hat)` AND `|pregate_sp| > €8/MWh` AND `|S_hat| > €5/MWh`, slash `BUFFER` (`4.5 → 1.5` on V3; `4.0 → 1.5` on `V5.2`), tighten `span` (`30.5 → 14.0` on V3; `6.0 → 4.0` on `V5.2`), front-load aligned weights (`[1.8..0.4]`), and widen the opposite side (`+€8` on V3; `m = 7.0` on `V5.2`). Whenever pre-gate momentum disagrees with today's physical forecast, **never touch the center or spacing** (eliminating the summer reversal wipeouts of the old `25%` trailing spread!).
   - **On pinned V3 (`6_V3_Idea2_TrendAlgn`):**
     - **60 MW:** **`FB1x +€1,193.4k` (`+28.5%`)**, **`S5 +€755.7k`**, **`FB2x +€1,066.2k`**, **`ex2d +€1,082.3k`**, positive in all 3 half-years (`+333k / +355k / +506k`), **Hossa `+€636k` / Flat `+€25k` / Bear `+€533k`**, and **Worst Day actually *improved*** (`−€100.5k → −€99.3k`)!
     - **180 MW:** **`FB1x +€2,610.4k` (`+25.4%`)**, **`S5 +€1,305.6k`** (vs `−€1,245k` for blind tight!), **`FB2x +€1,478.8k`**, **`ex2d +€2,295.1k`**, all 3 half-years (`+772k / +715k / +1,124k`), **Hossa `+€1,490k` / Flat `−€131k` / Bear `+€1,252k`**, and **Worst Day *improved*** (`−€305.8k → −€301.8k`)!
   - **On untrailed `V5.2_optW` (`P3_V5.2_Idea2_Trend`):**
     - **60 MW:** **`FB1x +€230.3k`** (`+€6.784M → +€7.014M`), **`S5 +€127.2k`** (vs `−€109.5k` for blind `m = 2`), **`FB2x +€197.3k`**, **`ex2d +€203.2k`**, all 3 half-years (`+58k / +39k / +133k`), mild WD increase (`−€70.9k → −€79.3k`).
     - **180 MW:** **`FB1x +€693.4k`** (`+€15.233M → +€15.927M`), **`S5 +€198.2k`** (vs `−€795.5k` for blind `m = 2`), **`FB2x +€244.5k`** (vs `−€450.4k`), **`ex2d +€605.3k`**, all 3 half-years (`+172k / +94k / +427k`), **Hossa `+€362k` / Flat `−€114k` / Bear `+€446k`**, WD `−€206.9k → −€243.4k`.
3. **Idea 1 (`Deadzone + High-Conviction Aligned Tightening` when `|S_hat| > €15`, WITHOUT center boost): `Good` for pinned V3, redundant on `V5.2`.**
   - On pinned V3 (`5_V3_Idea1c_Conv_t15`): **`+€863.3k` (`S5 +€467.6k`, `FB2x +€729.2k`) at 60 MW** and **`+€1,606.0k` (`S5 +€400.9k`, `FB2x +€387.1k`) at 180 MW**, positive in all 3 half-years. Adding an extra super-linear center boost (`4_V3_Idea1b_Boost12`) degraded 180 MW `S5` (`−€46.8k`), so keep pure aligned-side tightening without center boost. On `V5.2_optW`, Idea 1 is redundant (`−€143.2k` in 180 MW `S5`).
4. **Idea 3 (`Asymmetric Counter-Trend Pull-Back` standalone): `Not good`.**
   - Strictly dominated by Idea 2 on pinned V3 (`S5 +€36k` vs `+€1,306k` at 180 MW, worse WD `−€113.6k` vs `−€99.3k`), and loses `−€554.8k` in 180 MW `S5` on `V5.2_optW`.

---

## 1. Exact 549-Day Curve Leaderboards (`2023-07..2024-12`, `FB = 0.0187`)

### 1A. Pinned V3 (`f0b3bba`) — 60 MW (Phase 3)

| Policy | FB1x (EUR) | ΔFB1x | ΔS5 | ΔFB2x | MWh | WD (FB1x) | ex2d | `23H2 / 24H1 / 24H2` (k) | `Hossa / Flat / Bear` (k) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `0_V3_native` | +4,192,499 | 0 | 0 | 0 | 318,169 | −100,536 | 0 | `0 / 0 / 0` | `0 / 0 / 0` |
| `1_V3_flat_buf2` *(control)* | +4,428,667 | +236,168 | **−39,186** | +190,019 | 373,240 | −107,107 | +217,769 | `+64 / +61 / +111` | `+97 / +20 / +120` |
| `2_V3_flat_buf2_sp18` *(control)* | +5,095,191 | +902,692 | +96,604 | +702,537 | 479,386 | −124,000 | +843,198 | `+217 / +280 / +406` | `+381 / +105 / +416` |
| `3_V3_Idea1_Conv_t12` | +5,364,531 | +1,172,032 | +566,036 | +972,244 | 439,368 | −109,049 | +1,068,611 | `+323 / +344 / +505` | `+483 / +149 / +540` |
| `4_V3_Idea1b_Boost12` | +5,385,055 | +1,192,556 | +548,789 | +981,766 | 446,922 | −109,049 | +1,082,099 | `+353 / +314 / +525` | `+506 / +156 / +531` |
| **`5_V3_Idea1c_Conv_t15`** | +5,055,794 | +863,295 | +467,605 | +729,232 | 397,307 | −107,919 | +794,009 | `+274 / +211 / +378` | `+318 / +128 / +417` |
| **`6_V3_Idea2_TrendAlgn`** | **+5,385,857** | **+1,193,358** | **+755,718** | **+1,066,163** | 405,697 | **−99,294** | **+1,082,328** | **`+333 / +355 / +506`** | **`+636 / +25 / +533`** |
| `7_V3_Idea3_PullBack` | +5,182,229 | +989,730 | +434,178 | +826,786 | 429,279 | −113,562 | +902,440 | `+272 / +289 / +429` | `+437 / +54 / +498` |
| `8_V3_Combo_1c+2` | +5,570,011 | +1,377,512 | +728,948 | +1,178,856 | 447,881 | −106,678 | +1,265,335 | `+417 / +365 / +595` | `+629 / +115 / +633` |
| `9_V3_Combo_1+2+3` | +5,665,616 | +1,473,117 | +702,079 | +1,233,133 | 472,376 | −107,201 | +1,352,078 | `+423 / +397 / +653` | `+660 / +128 / +686` |

### 1B. Pinned V3 (`f0b3bba`) — 180 MW (Phase 4)

| Policy | FB1x (EUR) | ΔFB1x | ΔS5 | ΔFB2x | MWh | WD (FB1x) | ex2d | `23H2 / 24H1 / 24H2` (k) | `Hossa / Flat / Bear` (k) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `0_V3_native` | +10,295,683 | 0 | 0 | 0 | 931,626 | −305,841 | 0 | `0 / 0 / 0` | `0 / 0 / 0` |
| `1_V3_flat_buf2` *(control)* | +10,644,979 | +349,296 | **−464,258** | **−55,223** | 1,094,337 | −326,220 | +293,345 | `+67 / +72 / +210` | `+127 / −16 / +238` |
| `2_V3_flat_buf2_sp18` *(control)* | +11,405,639 | +1,109,956 | **−1,245,264** | **−629,433** | 1,402,670 | −375,836 | +940,831 | `+123 / +274 / +713` | `+477 / −73 / +707` |
| `3_V3_Idea1_Conv_t12` | +12,283,561 | +1,987,878 | +144,089 | +173,341 | 1,300,384 | −335,748 | +1,689,336 | `+439 / +505 / +1045` | `+825 / +76 / +1087` |
| `4_V3_Idea1b_Boost12` | +12,217,627 | +1,921,944 | **−46,802** | **−3,500** | 1,325,375 | −335,748 | +1,607,870 | `+480 / +374 / +1068` | `+846 / +74 / +1002` |
| **`5_V3_Idea1c_Conv_t15`** | +11,901,706 | +1,606,022 | +400,921 | +387,138 | 1,172,646 | −332,073 | +1,405,214 | `+481 / +276 / +850` | `+565 / +145 / +895` |
| **`6_V3_Idea2_TrendAlgn`** | **+12,906,112** | **+2,610,428** | **+1,305,608** | **+1,478,781** | 1,192,590 | **−301,753** | **+2,295,103** | **`+772 / +715 / +1124`** | **`+1490 / −131 / +1252`** |
| `7_V3_Idea3_PullBack` | +11,990,737 | +1,695,053 | +36,476 | +246,037 | 1,263,341 | −350,005 | +1,451,740 | `+386 / +442 / +867` | `+807 / −149 / +1037` |
| `8_V3_Combo_1c+2` | +12,904,445 | +2,608,761 | +661,983 | +828,610 | 1,320,981 | −327,985 | +2,289,962 | `+783 / +556 / +1270` | `+1255 / −3 / +1357` |

### 1C. Untrailed `V5.2_optW` (`HybridOpt`) — 60 MW & 180 MW

| Policy | **60 MW** FB1x (Δ) | **60 MW** ΔS5 / ΔFB2x / WD | **180 MW** FB1x (Δ) | **180 MW** ΔS5 / ΔFB2x / WD | `180 MW Hossa / Flat / Bear` (k) |
|---|---:|---|---:|---|---|
| `P0_V5.2_base` | `+€6,784k` (0) | `0 / 0 / −€70.9k` | `+€15,233k` (0) | `0 / 0 / −€206.9k` | `0 / 0 / 0` |
| `P1_V5.2_flat_m2` *(control)* | `+€7,010k` (`+€227k`) | **`−€109k`** / `+€153k` / `−€75.0k` | `+€15,402k` (`+€169k`) | **`−€795k`** / **`−€450k`** / `−€225.2k` | `+131 / −31 / +69` |
| `P2_V5.2_Idea1_Conv12` | `+€6,805k` (`+€21k`) | `+€5k` / `+€16k` / `−€70.9k` | `+€15,246k` (`+€13k`) | **`−€143k`** / **`−€150k`** / `−€211.4k` | `+92 / −40 / −40` |
| **`P3_V5.2_Idea2_Trend`** | **`+€7,014k` (`+€230k`)** | **`+€127k` / `+€197k`** / `−€79.3k` | **`+€15,927k` (`+€693k`)** | **`+€198k` / `+€245k`** / `−€243.4k` | **`+362 / −114 / +446`** |
| `P4_V5.2_Idea3_PullBk` | `+€6,827k` (`+€44k`) | **`−€59k`** / `+€10k` / `−€76.6k` | `+€15,228k` (`−€5k`) | **`−€555k`** / **`−€509k`** / `−€234.2k` | `+84 / −158 / +68` |
| `P5_V5.2_Combo_1+2` | `+€7,005k` (`+€222k`) | `+€110k` / `+€186k` / `−€79.3k` | `+€15,820k` (`+€587k`) | `+€2k` / `+€44k` / `−€243.4k` | `+353 / −127 / +361` |

---

## 2. Live 2025 Caveat & Deployment Path

- **Why `Idea 2` fixes the old `25%` trailing-spread bug:** In live spring/summer 2025, blindly shifting every quote center by `25%` of yesterday's spread caused large losses whenever weather/crowding reversed. `Idea 2` **never shifts the quote center** and **never acts when `pregate_sp` disagrees with today's forecast**; it only deploys tighter, front-loaded rungs on the side already favored by both today's forecast and yesterday's tape.
- **Required live check before promoting:** Because live multi-team virtual flows can dampen 1-day spread persistence relative to the zero-team archive, replay `6_V3_Idea2_TrendAlgn` (and `5_V3_Idea1c_Conv_t15`, which does not rely on `pregate_sp` at all!) on the settled live 2025 60 MW rounds before promoting to the live writer or Phase 4 (180 MW).
