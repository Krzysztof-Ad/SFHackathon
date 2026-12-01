# V9 / V10 Audit & Small High-Certainty Upgrades (`May–Nov 2028` Final Hour)

**Prepared:** 29 November 2026 (`~07:22 CET`, final ~38 min of Phase 4 `180 MW`, `May–Nov 2028`)  
**Audited commits:** V9 (`c210b1b`), V10 (`d1c24be`), and reconciled with V10.5 (`6230c76`, live on `origin/main`: `REV_SCALE=0.25/clip ±9`, `Monday 0.5× m_erl_pm`, `Engine 5 slope 0.007/clip 10`, `zero-scan live.py P0` — **all 5 Tier-1 upgrades below remain unimplemented in V10.5 and still hold**).  
**Scope:** Analysis & copy-paste-ready upgrade proposals only — **zero edits to `src/` or `current.md`**.

---

## 0. Evaluation Dataset & Exact V9 / V10 Baselines

All tests ran strictly walk-forward (zero leakage, `days <= D−2`, `D−1` context strictly `<= 10:00 UTC`, weekly 7-day refit; key crowd changes also verified at live 1-day refit cadence) on our frozen local ledger cache (`~/.local/state/sfhackathon/live/ledger.sqlite3`):
- **389 walk-forward 180 MW days** (`2026-12-13..2028-05-07`), including **100% continuous coverage of the `May–Nov 2027` target analog (199d)** and **294 live 180 MW revision days** (`146` in `May–Nov 2027`, `13` unseen in `2028`).
- Impact grading: `FB26 = 0.0265 EUR/MWh/MW` (exact measured `λ_DA 0.0065 + λ_settle 0.0184 ≈ 0.0251`, verified on 408 live curve files including 5 days in 180 MW era `λ_DA = 0.00646` and May–Nov `0.00543`) and `FB45 = 0.0450` (extreme stress).

| Baseline (389d WF) | ALL FB26 (`t`, `wd`, `ex2`) | ALL FB45 (`t`) | May–Nov 27 (199d) FB26 / FB45 (`t26`) | Dec26–Apr27 (139d) | Nov16–May28 (51d) | Rev2028 (13d) | `r` / `slp` / `\|MW\|` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **V9 BASE** (no rev, `c210b1b`) | `+5,811.2k` (`+3.59`, `-222k`, `+4,938k`) | `+3,898.2k` (`+2.42`) | `+2,787.7k` / `+1,966.2k` (`+2.80`) | `+2,516.8k` | `+506.7k` | `+226.9k` | `+0.144` / `1.08` / `86.4` |
| **V9 WITH REV** (`c210b1b`) | `+4,942.3k` (`+2.50`, `-338k`, `+4,167k`) | `+2,392.4k` (`+1.21`) | `+2,766.7k` / `+1,509.7k` (`+1.96`) | `+2,031.3k` | `+144.3k` | `-39.5k` | `+0.130` / `0.74` / `103.8` |
| **V10 BASE** (no rev, `d1c24be`) | `+5,806.9k` (`+3.59`, `-215k`, `+4,927k`) | `+3,909.7k` (`+2.43`) | `+2,784.0k` / `+1,963.6k` (`+2.76`) | `+2,516.6k` | `+506.3k` | — | `+0.144` / `1.07` / `83.6` |
| **V10 WITH REV** (LIVE `d1c24be`) | **`+5,940.5k`** (`+3.46`, `-291k`, `+5,127k`) | **`+3,875.4k`** (`+2.26`) | **`+3,042.1k`** / **`+2,091.6k`** (`+2.63`) | `+2,562.1k` | `+336.3k` | `+123.5k` | `+0.146` / `1.02` / `88.6` |

### What V9.5 / V10 (`d1c24be`) Already Fixed vs What Still Holds
V9.5/V10 already landed:
- Full `spread_pure` + `crowd_base * crowd_health` target consistency in `HR7`, `DAY4`, `rev_model`.
- Hot-path `own_results` parsing in `src/live.py`.
- Smooth soft deadzone `SIZE_C_AT_180 = 16.0`, `DEADZONE_EUR = 1.0` (`excess = |s| - 1.0`) + `1.20×` solar-floor boost (`util < 0.25`).
- Scalar band-aid `REV_SCALE = 0.42`, `REV_OUT_CLIP = 11.0` on Engine 4 (fixing V9's `−€869k` crash, lifting V10 to `+5,941k`).
- Exponential-decay outage overhang (`tau=24h`, `36h`, `1.25× NUC`).

**Six clean, high-certainty upgrades are STILL NOT in V10 (`d1c24be`)**, listed in priority order below.

---

## 1. Tier 1 — Highest-Certainty Upgrades NOT Yet in V10

### Upgrade 1 (BIGGEST WIN): Replace Engine 4's Noisy 6-Col `REV_SCALE=0.42` Band-Aid with Clean 2-Feature Revisions (`rev_load_1_17` + `intra_rev_da_res_1_17`)

**Why V10 still leaves `>+€430k` on the table (`+€443k` at `FB45`, `-€67k` worse worst-day):**
Forensic OLS decomposition across all 294 live 180 MW revision days (7,020 hours) — plus verification on 6 months of 2024 raw archive `forecasts/` (`635,904` rows) showing `corr(f1+f2, legacy) = 0.935–0.976` and `sd(f1+f2)/sd(legacy) = 0.98–1.04` — revealed why V9/V10's 6-feature Engine 4 is still noisy even after multiplying by `0.42`:
1. **`day_rev_da_res_1_9` is 141% OVER-CROWDED (WRONG SIGN!):** `b_phys = +4.68`, `b_resid = -6.62` → net `b_errB = -1.28 EUR/GW` (`rev_model` learns `-2.9..-11.2 EUR/GW` on every fold while `REV_PRIOR_DAY9 = +3.0` forces the opposite sign!).
2. **Day-level wind & solar revisions are 75–103% crowded out** (`rev_wind_1_9`: 103% crowded; `day_rev_solar_1_17`: 99% crowded; `day_rev_da_res_1_17`: 78% crowded) and drive `-291k` worst-day synoptic blowups (`V10 WITH REV` still drops `FB45` below `V10 BASE`: `+3,875k` vs `+3,910k`, and drops `Nov16–May28` from `+506k → +336k`!).
3. **Only TWO revision channels are cleanly uncrowded and 5/5 positive across EVERY seasonal slice** (`Dec26–Apr27`, `May–Aug27`, `Sep–Nov27`, `May–Nov27`, `Dec27–May28`):
   - **`rev_load_1_17`**: only 40% crowded, `b_errB = +18.95 EUR/GW` (`t = +2.08`), tiny `sd = 0.195 GW`, positive in 5/5 slices (`+8.1 / +24.8 / +40.9 / +52.3`).
   - **`intra_rev_da_res_1_17 = rev_da_res_1_17 − day_rev_da_res_1_17`** (zero-mean intraday shape): `b_errB = +3.47 EUR/GW` (`t = +2.19`), positive in 5/5 slices (`+5.85 / +2.36 / +1.45 / +0.66`), captures summer intraday solar + winter intraday wind/load with **zero** day-level variance blowup.
4. `REV_ORTH_ALPHA = 600` + `season_floor = 0.25` severely under-regularizes `rev_model`. Raising `REV_ORTH_ALPHA = 2500`, setting `season_floor = 1.0`, `min_rev_days = 25`, `clip = 12.0`, and blending `50%` clean prior (`0.012 * rev_load + 0.0025 * intra_rev_res`) + `50%` WF Ridge (which naturally converges to `(+15.4, +1.5) EUR/GW` on the latest fold!) wins **8/8 slices simultaneously** on a completely flat plateau (`pw ∈ [0.0, 0.6]`, `alpha ∈ [1500, 4000]`, `clip ∈ [8, 16]`):

| Engine 4 Config (389d / 294 rev days) | ALL FB26 (`t`, `wd`, `ex2`) | ALL FB45 (`t`) | May–Nov 27 FB26 / FB45 (`t26`) | Dec26–Apr27 | Nov16–May28 | Rev2028 (13d) | `r` / `slp` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **V10 WITH REV (LIVE `d1c24be`)** | `+5,940.5k` (`+3.46`, `-291k`, `+5,127k`) | `+3,875.4k` (`+2.26`) | `+3,042.1k` / `+2,091.6k` (`+2.63`) | `+2,562.1k` | `+336.3k` | `+123.5k` | `+0.146` / `1.02` |
| Pure WF 2-Feat (0% prior, `L_IRES`) | `+6,193.3k` (`+3.82`, `-222k`, `+5,328k`) | `+4,163.4k` (`+2.58`) | `+3,039.9k` / `+2,125.9k` (`+2.98`) | `+2,606.7k` | `+546.7k` | `+266.0k` | `+0.152` / `1.10` |
| **★ Clean 2-Feat 50/50 (`BLEND50_L_IRES`)** | **`+6,369.9k`** (`+3.92`, **`-224k`**, `+5,512k`) | **`+4,318.5k`** (`+2.67`) | **`+3,097.3k` / `+2,175.4k`** (`+3.02`) | **`+2,735.7k`** | **`+536.9k`** | **`+253.6k`** | **`+0.155` / `1.11`** |
| *Δ vs V10 LIVE (`d1c24be`)* | **`+429.4k`** (`+0.46 t`, `+67k wd`) | **`+443.1k`** (`+0.41 t`) | **`+55.2k` / `+83.8k`** (`+0.39 t`) | **`+173.6k`** | **`+200.6k`** | **`+130.1k`** | `+0.009` |

*Exact ~20-line change in `src/strategy.py`:*
- Replace `_coalesce_rev_frame` with 2 columns:
  1. `rev_load_f12_1_17.combine_first(rev_load_1_17)`
  2. `(rev_res_f12_1_17 - day_rev_res_f12_1_17).combine_first(rev_da_res_1_17 - day_rev_da_res_1_17)`
- Constants: `REV_ORTH_ALPHA = 2500.0`, `REV_SEASON_FLOOR = 1.0`, `REV_MIN_DAYS = 25`, `REV_PRED_CLIP = 12.0`, `REV_PRIOR_WEIGHT = 0.50`, `REV_PRIOR_LOAD = 0.012`, `REV_PRIOR_INTRA_RES = 0.0025` (drop `REV_SCALE = 0.42` / `REV_OUT_CLIP = 11.0`).
- In `fit_settlement`: pass `season_floor=1.0` for `w_r` and gate on `n_rev_days >= 25`.
- In `predict_components`: `rev_prior = np.clip(0.012 * rl + 0.0025 * intra_res, -12.0, 12.0)` and `rev_hat = 0.50 * rev_prior + 0.50 * np.clip(model.rev_model.predict(x_rev), -12.0, 12.0)`.

---

### Upgrade 2: `DAY` Engine Overhaul — Drop `dm2_eth`, Tighten `SEASON_WEIGHT_FLOOR: 0.25 → 0.15`, Add `day_mean_solar_std_cf` + Lag-1 `gas_chg_7d_s1`, Raise `DAY_ORTH_ALPHA: 250 → 400`

**6-year validated (`2023–24` zero-team archive 731d + `2025–26` live 660d + `2026–28` 180 MW 389d), zero new API calls, zero changes to `src/live.py`:**
1. **Drop `dm2_eth` from `DAY4`:** Independently confirmed by two subagents — pure noise (`r = -0.003` in 2023–24, `-0.014` in May–Nov 27, heavy `4.4σ` tails). Free **`+118.2k` ALL / `+122.3k` May–Nov 27** (`FB45 +129.7k`, lower `|MW|`), also `+83.4k / +91.0k` with rev.
2. **Tighten `SEASON_WEIGHT_FLOOR: 0.25 → 0.15`:** Monotonic improvement across ALL 4 slices (`+63.9k` ALL, `+35.5k` MN27, `+9.1k` DA27, `+19.3k` NM28, `wd -222k → -209k`, `FB45 +65.0k`). Prevents winter `wind_std` sign flip (`+4.80` Jul vs `-1.92` Jan) from contaminating Summer–Autumn 2028 while keeping `n_eff_day = 259d`.
3. **Add `day_mean_solar_std_cf = day_mean(std(solar_f1..4) / solar_installed_mw)` to `DAY`:** 100% outlook-only, capacity-growth invariant (`22.3 → 27.3 GW`), uncrowded (`c(resid) = +0.043`), same negative sign across all 6 years (`e_load`: `-0.183` 2023–24, `-0.112` 2025–26, `-0.246` May–Nov 27; `err_v9 = -0.147`; 4/4 quarters of 2027 negative).
4. **Add strictly PIT lag-1 `gas_chg_7d_s1 = gas(D−1) − gas(D−8)` to `DAY` + `DAY_ORTH_ALPHA = 400`:** `live_commodities` PIT audit verified `0/3,648` leaking rows (`trade_date <= D−2`); lag-1 uses `trade_date <= D−3` so it is **guaranteed already in `commodities` passed to `plan_orders()` before round `D`'s cold sync**. Negative across all 6 years (`2023–24 May–Nov 428d: sp r = -0.120, t = -2.50`; `2025–26: -0.026`; `180MW: -0.129`, 5/5 subperiods negative, uncrowded `c(resid) = -0.053`).

| Variant (on V9 BASE, 389d) | ALL FB26 (Δ) | ALL `t` / `wd` / `ex2` | ALL FB45 (Δ) | May–Nov 27 FB26 (Δ) | MN27 `t` / `wd` / FB45 | DA27 Δ | NM28 Δ |
|---|---:|---:|---:|---:|---:|---:|---:|
| V9 BASE | `+5,811.2k` | `+3.59 / -222k / +4,938k` | `+3,898.2k` | `+2,787.7k` | `+2.80 / -170k / +1,966k` | `+2,516.8k` | `+506.7k` |
| `DAY3 (drop dm2_eth) + fl=0.15` | `+5,990.9k` (`+179.6k`) | `+3.72 / -209k / +5,127k` | `+4,089.6k` (`+191.3k`) | `+2,933.9k` (`+146.2k`) | `+2.92 / -149k / +2,120k` | `+10.1k` | `+23.3k` |
| `DAY3 + sol_cf + fl=0.15` *(outlook-only)* | `+6,179.5k` (`+368.2k`) | `+3.91 / -209k / +5,316k` | `+4,305.5k` (`+407.3k`) | `+3,204.8k` (`+417.1k`) | `+3.26 / -120k / +2,399k` | `-20.9k` | `-27.9k` |
| **★ `DAY5 (sol_cf+gas7s1) fl=0.15 dA=400`** | **`+6,454.9k` (`+643.6k`)** | **`+4.00 / -209k / +5,578k`** | **`+4,570.5k` (`+672.2k`)** | **`+3,361.0k` (`+573.3k`)** | **`+3.34 / -137k / +2,552k`** | **`+54.2k`** | **`+16.1k`** |

- **7/7 months May–Nov 2027 positive** (`+138, +45, +43, +86, +146, +1, +103k`), and also wins on `V9 WITH REV` (**`+435.1k` ALL / `+433.5k` May–Nov 27 / `+453.4k` FB45 / `+44.7k` unseen Feb19–May07 2028**).
- *Note:* All 7 features in `HR7` passed leave-one-out audit (`util_hi45` `-444k`, `load_ramp_1h` `-194k`, `wind_std` `-172k`, `res_gap` `-150k`, `m_erl_pm` `-146k`, `wind_front_6h` `-135k`, `eve_solar_drop` `-38k`) — **keep `HR7`, `ORTH_HALFLIFE_DAYS=240`, `ORTH_ALPHA=900` unchanged**.

---

### Upgrade 3: Re-Calibrate Component Weights (`CROWD_SCALE = 1.20`, `ORTH_SCALE = 0.75`, `DAY_ORTH_SCALE = 0.60`)

**Mechanistic reason:** `crowd_eff` is mechanically attenuated by circular hour smoothing + `LAM_DAY=0.90` + `crowd_health` damping. Joint zero-intercept OLS `sp_pure ~ [crowd_eff, orth_clip, day_clip]` across 9,288 hours gives:
- **ALL (389d):** `beta = [+1.30 ± 0.10, +0.70 ± 0.11, +0.35 ± 0.24]` — `crowd_eff` is **3.0σ above 1.0** and **`> 1.11` in every single era** (`Dec26–Apr27: 1.11`, `May–Nov27: 1.43`, `Nov16–May28: 1.70`, `Feb19–Apr30 28 unseen: 1.26`).
- Re-weighting from `(1.00, 0.85, 0.75)` → `(1.20, 0.75, 0.60)` lifts `r: +0.143 → +0.149`, adds **`+255.7k` on V9 BASE** (`wd -222k → -193k`, `FB45 +102k`) and **`+492.2k` on V9 WITH REV** (`t_diff = +1.56`, `wd -338k → -298k`, `FB45 +400k`), winning **all 4 eras on both BASE and REV**.
- *Note if combining with Upgrade 2 (`DAY5`)*: since Upgrade 2 improves `DAY` significantly and raises `DAY_ORTH_ALPHA` to `400`, keep `DAY_ORTH_SCALE` at `0.65–0.75` if taking Upgrade 2, and apply `CROWD_SCALE = 1.15–1.20` (or Upgrade 4 below — don't double-boost `crowd_eff`!).

---

### Upgrade 4: Raise `LAM_DAY: 0.90 → 1.00` & Decouple `crowd_health` from `diurnal_phys` (`sep_resid + DIURNAL_PHYS_WEIGHT = 0.60`)

**Mechanistic reason:** In V9/V10, `diurnal_phys` (`0.75 * EWM_30d(phys_dev)`) is added *inside* `crowd_base` before multiplying by `crowd_health`. When rivals pivot (`crowd_health` drops toward `0.50`), V9/V10 mistakenly damps the **physical** summer midday solar / night wind bias alongside the rival residual! Separating `crowd_eff = crowd_resid * crowd_health + DIURNAL_PHYS_WEIGHT * diurnal_phys` (and setting `LAM_DAY = 1.00` + `DIURNAL_PHYS_WEIGHT = 0.60` so total variance stays calibrated) was verified at **BOTH weekly (7d) and live daily (1d) refit cadences**:

| Config (389d WF) | Weekly BASE Δ (`t_diff`) | Weekly MN27 Δ (`t_diff`) | Daily BASE Δ (`t_diff`) | Daily MN27 Δ (`t_diff`) | Weekly REV Δ (`t_diff`) | Daily REV Δ (`t_diff`) | Months > 0 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`LAM_DAY = 1.00` only** (1 constant!) | **`+176.9k`** (`+1.51`) | **`+123.6k`** (`+1.81`) | **`+153.3k`** (`+1.31`) | **`+112.9k`** (`+1.66`) | **`+203.2k`** (`+1.87`) | **`+222.6k`** (`+2.03`) | **12 / 17** |
| **`LAM_DAY=1.00 + sep_resid + dpw=0.60 + pure`** | **`+467.5k`** (`+1.11`) | **`+410.3k`** (`+1.40`) | **`+512.2k`** (`+1.17`) | **`+487.5k`** (`+1.55`) | **`+622.2k`** (`+1.62`) | **`+727.3k`** (`+1.79`) | **12–13 / 17** |

- `LAM_DAY = 1.00` alone is a **1-number change** that wins all 4 slices at both weekly and daily cadence (`+177k` to `+223k`, `t_diff = +1.51..+2.03`).
- `sep_resid + dpw=0.60` lifts May–Nov 27 correlation from **`r = +0.148 → +0.168`** (`+410k..+505k` in May–Nov 27, 58–60% daily win rate).
- *Interaction caution:* `LAM_DAY=1.00 + sep_resid` already raises `crowd_eff` effective magnitude (`|MW|: 86.4 → 91.0`), so if taking Upgrade 4, keep `CROWD_SCALE = 1.00` (do NOT stack `CROWD_SCALE = 1.20` on top of Upgrade 4 without re-checking `FB45`).

---

### Upgrade 5 (Zero-Downside 1-Constant Fix): Widen `LIMIT_GUARD_EUR: 45.0 → 120.0`

- **100% of blocked hours** (`45/45` BASE, `44/44` REV, `46/46` V10) were **BUY scarcity spikes** (`da = 200..290 EUR` vs linear Ridge `pred_da ≈ 160 EUR`), NOT fat-finger errors!
- Filling them adds **`+36.1k` ALL / `+41.2k` May–Nov 27 (4/4 wins on Oct 6–7, `sp = +53.5..+65.8`) / `+14.7k` Nov16–May28** at `LIMIT_GUARD_EUR = 120.0` (blocks only 1 extreme hour, keeps a real fat-finger safety rail, zero worst-day worsening).
- Exact curve check also confirmed BUY hours suffer adverse selection on *cheap* fills (`da < pred_da - 30` → `E[sp] = -4.0 EUR`), whereas *expensive* scarcity fills (`da > pred_da + 15`) average `E[sp] = +9.8..+25.8 EUR`.

---

## 2. Operational Diagnostic Worth Checking in `src/live.py`

- **Refit cadence (`+24h` daily vs `+168h` weekly):** Subagent 1 ran exact parity at both cadences and observed that **daily refit (`+24h`) earned `−€547k` LESS on V9 BASE (`+5,264k` vs `+5,811k`) and `−€484k` LESS with rev (`+4,458k` vs `+4,942k`)** than 7-day refit! Worth double-checking on V10 (`live.py` line 441: `completed_count < self._fitted_live_count + 24` → `+ 168`) — throttling refits to every 7 simulated days may both cut CPU jitter on the 20s clock and reduce Ridge parameter churn.

---

## 3. Verified Dead Ends — Do NOT Waste Time On These

All thoroughly tested strictly walk-forward on the same 389d / 294-rev-day ledger and decisively **REJECTED**:

| Idea | Why Rejected (Exact Walk-Forward Result) |
|---|---|
| **Any `D−1` lag-1 signal (`m_resid`, `m_eth`, `m_erl` splits, `d1_da` surprises)** | **The `D−1` Cancellation Law:** crowd reaction and physical persistence cancel on `spread = phys + resid`. Lag-1 crowd updates lost `-174k..-706k`; `m_eth` lost `-143k..-257k` (beta flips wrong sign right at `2028-05-01`!); `m_erl` splits lost `-121k..-1,588k`; `d1_da` shift(1) moved `DA_MAE` by `0.01 EUR` (`8.65→8.64`, `-6k`). Keep `RESID_LAG_DAYS=2`, `m_erl_pm`, `m_da`. |
| **Adding any new hourly feature to `HR7`** (`dS2`, `util_lo20/15`, `wind_cf`, `solar_cf`, `res_std`, `dL2`) | Every single candidate lost **`-252k` to `-559k` ALL** (`-164k` to `-501k` May–Nov 27) in strict WF. Keep `HR7` untouched. |
| **`th_ann_ratio_30d` / `th_ann_drop_1d` / `co2_chg_7d` in `DAY`** | `th_ann_ratio_30d` failed 6-year check (`2023–24: -0.005`, `2025–26: +0.016`, loses `-79k` DA27 & `-104k` NM28); `th_ann_drop_1d` lost `-156k`; `co2_chg_7d` lost `-44k` MN27 / `-75k` NM28. |
| **Multi-rung passive ladders / Fair-value guard** | Classic adverse selection on cheap BUY fills (`E[sp] = -4.0 EUR`). Every 2-rung/passive ladder lost `-13k` to `-984k`. Single wide-guard marketable order dominates. |
| **Higher `SIZE_C` (`>= 18` hard dz) / `SIZE_POWER != 1` / Asymmetric buy-sell / Util-cliff dampening** | `C>=18` crushes `FB45` (`-354k` BASE / `-527k` REV); `util > 0.55` has the *highest* slope (`1.56`), so cliff-dampening loses `-139k`; buy/sell asymmetry reverses in unseen 2028. |
| **Wider `DAY_ORTH_PRED_CLIP` (`6 → 10/14`) / Online rolling meta-OLS** | Wider clip hurts ALL (`-43k`), MN27 (`-25k`), NM28 (`-66k`), worst day (`-222k → -276k`). Online rolling 3-weight meta-OLS loses `-33k..-237k`. |

---

## 4. Fastest Safe Pick-List for the Final 35 Minutes (Minimal Diff)

If picking only the **cleanest, lowest-risk, non-overlapping surgical edits on top of V10 (`d1c24be`)**:
1. **Engine 4 clean 2-feature replacement** (`rev_load_1_17` + `intra_rev_da_res_1_17`, `alpha=2500`, `season_floor=1.0`, `clip=12`, 50/50 prior `0.012 / 0.0025`) — **~20 lines, `+429k` FB26 / `+443k` FB45 / `+67k` better worst day over V10**.
2. **`LIMIT_GUARD_EUR = 120.0`** — **1 constant, `+36k` ALL / `+41k` May–Nov 27**.
3. **`LAM_DAY = 1.00`** *(or full `LAM_DAY=1.00 + sep_resid + DIURNAL_PHYS_WEIGHT=0.60`)* — **1–8 lines, `+177k..+468k` BASE / `+203k..+622k` REV, wins at both 1d & 7d refit**.
4. **`DAY` upgrade:** drop `dm2_eth`, `SEASON_WEIGHT_FLOOR = 0.15`, add `day_mean_solar_std_cf` + lag-1 `gas_chg_7d_s1`, `DAY_ORTH_ALPHA = 400` — **~15 lines, `+644k` BASE / `+573k` May–Nov 27 / `+435k` REV, 6-year validated**.

*(Note: because the user asked to skip the combined run and push this report immediately, verify Upgrades 1 + 3 + 4 together in one ~15s `strategy.py replay` pass before deploying live so total `|MW|` and `FB45` remain cleanly balanced — in particular, do NOT stack `CROWD_SCALE = 1.20` on top of `LAM_DAY=1.00 + sep_resid`.)*
