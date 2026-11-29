# V6: Multi-horizon Crowd-Footprint Tracker + Orthogonal Edges (`Orth4`) + Convex Limit-Guarded Execution

## Summary

In Phase 4 (`180 MW` per side, `2026-11-23` onward), rival virtual bidding tripled and inverted standard physical spread forecasts (`corr(phys_hat, phys) = +0.227`, `corr(phys_hat, resid) = −0.550`, net `corr(phys_hat, spread) = −0.019`). Passive symmetric ladders centered on physical fair value (V3/V4 style) lost **−€1,265k** over 189 walk-forward days (`−€6.7k/day`, `t = −1.29`) due to adverse selection and crowd pushback.

**V6** (`src/strategy.py`, `src/live.py` on `main`) exploits the two largest structural edges in the 180 MW phase:

1. **Multi-horizon Crowd-Footprint Tracker (`resid = spread − (0.0178·e_rl − 0.0095·e_th)`):**
   - Strips out ~90% of weather variance (`std` drops from `€63.3/MWh` to `€26.2/MWh`), isolating the persistent aggregate virtual-bidding impact of the ~20 rival teams.
   - Tracks per-hour `resid` strictly lagged by `2` days (`days <= D−2`, zero `D−1` leakage), clipped at `±€80/MWh`, blended across 3 horizons (`hl = 5d / 12d / 25d`, weights `0.45 / 0.35 / 0.20`), circularly smoothed across adjacent hours (`h−1, h, h+1`), and combined as `intraday_dev + 0.75 × day_mean`.
   - Adapts automatically as rival crowding rotates across seasons (e.g., midday `09–14 UTC` flipping from `−€15..−€21` in winter to `+€10..+€15` in May–June).
2. **Four Clean Economically Invariant Orthogonal Edges (`Orth4`):**
   - Heavily regularized zero-intercept weighted Ridge (`alpha = 600`, `120d` recency half-life, trained strictly on 180 MW days `<= D−2` against `spread − crowd_base`, clipped `±€25`, scaled `0.75×`):
     - `wind_std`: wind forecaster disagreement (uncertainty drives asymmetric positive balancing cost).
     - `res_gap`: `mean_res − da_res` (uncrowded forecaster-mix bias).
     - `res_ramp_1h`: hourly residual-load ramp (thermal ramp derating).
     - `m_erl_pm`: strictly pre-gate `D−1` morning (`00:00–10:00 UTC`, ended by `11:00 UTC < 12:00 UTC` gate) realised residual-load error applied to `11:00–23:00 UTC` — **fades rival bots' over-crowded momentum trades** (`corr(m_erl, resid) = −0.293`, `corr(m_erl, spread[11..23]) = −0.112`).
3. **Convex High-Conviction Sizing + Limit-Guarded Marketable Execution:**
   - Places **one order per active hour on the favored side only** (no adversely selected passive counter-ladder): `q = min(cap, (cap / 180) × 11.0 × |S_hat|^1.25)`.
   - Limit price anchored at `da_hat ± €45/MWh` (clamped to brief bounds), preserving 99.6% of marketable P&L while guarding against extreme clearing spikes.
   - Sub-second fit (`< 0.2s`) and `< 5ms` incremental hot-path D-1 ingestion for the `20s` clock.

## Walk-Forward Evidence (Zero Leakage)

Evaluated strictly walk-forward via production `sfhackathon.strategy.plan_orders()` across **212 settled 180 MW days (`2026-12-13..2027-07-12`)**, charging own realistic combined DA + settlement impact (`FB = 0.0265 EUR/MWh/MW`, i.e., `€4.77/MWh` at full 180 MW) and extreme 2× stress (`FB = 0.0450 EUR/MWh/MW`, `€8.10/MWh` at 180 MW):

| Model / Execution (180 MW) | Realistic `FB=0.0265` | Per day | Daily `t` | Worst day | Extreme `FB=0.0450` (`t`) | Untouched 23d Holdout (`Jun 20..Jul 12`) |
|---|---:|---:|---:|---:|---:|---:|
| Passive ladder (`da_hat + phys_hat`, 189d) | −€1,265k | −€6.7k | −1.29 | −€235k | −€1,948k (−1.97) | — |
| Pure `phys_hat` marketable (189d) | −€2,682k | −€14.2k | −1.70 | −€357k | −€4,268k (−2.70) | — |
| Raw spread `hour_ewm15` marketable (189d) | −€10k | −€0.1k | −0.01 | −€155k | −€767k (−1.17) | — |
| **V6 Production (`slow(5,12,25) + Orth4`, Conv + Guard ±45, 212d)** | **+€4,486k** | **+€21.2k** | **+3.45** | **−€164k** | **+€3,314k (+2.56)** | **+€470k (+€20.4k/d)** |

Monthly net P&L (`FB = 0.0265`): `2026-12: +682k`, `2027-01: +418k`, `2027-02: +406k`, `2027-03: +931k`, `2027-04: +161k`, `2027-05: +1,287k`, `2027-06: +672k`, `2027-07 (partial 12d): −71k` (**7/7 full months positive**, `57%` positive days, mean `|MW| = 89.9 MW`).

## V6.1 Autumn/Winter Upgrade (`Orth5 + crowd_health`, 287 days `2026-12-13..2027-09-25`)

Added two strictly point-in-time upgrades specifically targeting the upcoming Autumn/Winter (`Oct–Feb`) transition and regime flips:
1. **`util_hi50 = max(0, util − 0.50)` (`Orth5`, `alpha = 500`, `scale = 0.80`):** captures the autumn/winter thermal scarcity cliff (positive across all 4 seasons, `+0.119` correlation with `spread − crowd_base` in September, largest standardized beta `+3.64`).
2. **Self-calibrating `crowd_health` dampener (`hl = 10d`, `floor = 0.35`, strictly lag `D−2`):** scales `crowd_base` smoothly in `[0.35, 1.0]` based on its trailing 10-day realized slope against `clip(spread, ±120)`, cutting regime-flip drawdowns (July–August improved by `+€331k`) while preserving full winter/spring/autumn upside.

| Version (287 WF days, `Dec 2026..Sep 2027`) | Realistic `FB=0.0265` (`t`) | Extreme `FB=0.0450` (`t`) | Winter `Dec–Feb` | Summer `Jul–Aug` | Autumn `Sep` |
|---|---:|---:|---:|---:|---:|
| V6.0 (`Orth4`, no health dampener) | +€3,812k (+2.60) | +€2,299k (+1.58) | +€1,495k | −€1,095k | +€350k |
| **V6.1 (`Orth5 + util_hi50 + crowd_health`)** | **+€4,188k (+3.24)** | **+€2,761k (+2.15)** | **+€1,492k** | **−€764k** | **+€434k** |

## V7 Final-Push Upgrade (`HR6 + DAY3`, 325 WF days `2026-12-13..2027-11-02`)

A full-year 70-feature screen across all 4 quarters of the 180 MW era identified three high-SNR **4/4-quarter sign-consistent uncrowded signals** missing from V6.1:
1. **24h synoptic day-mean forecaster mismatch (`day_mean_res_gap` `REM_ALL = +0.099`, `Q4 = +0.150`; `day_mean_dW4` `−0.072`, `Q4 = −0.138`):** rivals crowd hourly `res_gap` (`c_res = −0.333`) far more than the 24h synoptic day mean (`c_res = −0.211`).
2. **Weather-front passage (`wind_front_6h = da_wind(h+3) − da_wind(h−3)`) and lag-2 persistent thermal outage gap (`dm2_eth`):** 100% uncrowded (`c_res = +0.019` and `−0.008`), same sign in all 4 quarters.
3. **`load_ramp_1h` and `util_hi45`:** stronger and more consistent across all 4 quarters than `res_ramp_1h` / `util_hi50`.

Separating hourly (`HR6`, `alpha = 900`, `scale = 0.85`) and daily-average (`DAY3`, `alpha = 250`, `clip = ±€6/MWh`, `scale = 0.75`) zero-intercept weighted Ridges lifts full-year 325-day walk-forward P&L to **+€4,712k (`11/12` months positive, `4/4` quarters positive)**:

| Version (325 WF days, `Dec 2026..Nov 2027`) | `r` | `FB=0.0265` (`t`) | `FB=0.0450` (`t`) | Q1 Win | Q2 Spr | Q3 Sum | Q4 Aut (`Sep–Nov`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| V6.1 (`Orth5 + crowd_health`) | +0.137 | +€4,285k (+3.19) | +€2,744k (+2.05) | +€1,492k | +€2,401k | −€138k | +€530k |
| **V7 (`HR6 + DAY3 + crowd_health`, LIVE)** | **+0.150** | **+€4,712k (+3.08)** | **+€3,052k (+2.01)** | **+€1,357k** | **+€2,104k** | **+€228k** | **+€1,023k** |

## V7.5 Upgrade: Pre-Gate Revisions + Planned Thermal Outage Overhang (from `update_v6.md`)

Auditing [update_v6.md](../update_v6.md) across all 345 real 180 MW days (`8,256` hours) showed that nonlinear `w_cf` / `s_cf` / 12-month load waves were completely crowded out (`corr(w_cf_quad, spread) = +0.003`, `corr(l2_m_l1, spread − V7) = −0.002`), whereas **pre-gate forecast revisions (`/api/game/forecasts`) remained massively uncrowded** on the 44 live 180 MW days with saved revisions (`2027-06-14..2027-10-21`):
- `rev_da_res_1_17`: `corr(spread − V7) = +0.185` (`H1 +0.232 / H2 +0.154`, slope `+0.0099 EUR/MWh/MW`).
- `rev_solar_1_17`: `corr(spread − V7) = −0.270` (`H1 −0.211 / H2 −0.325`, slope `−0.0211 EUR/MWh/MW`).
- Adding Engine 4 (**50% physics prior + 50% adaptive live 180 MW Ridge**, clip `±€18`) lifted 44-day walk-forward P&L from `+€278k` (`+€6.3k/d`, `r = +0.115`, `FB45 +€103k`) to **`+€1,392k` (`+€31.6k/d`, `r = +0.208`, `t = +2.05`, `FB45 +€1,120k`)**.
- Engine 5 adds a strictly PIT conservative planned-outage extension overhang (`+0.0025 EUR/MWh/MW`, cap `+€12`) from `/api/game/outage-notices` (`~0.07s` fetch) for planned outages (`lead >= 48h`) ending within the preceding 24h.

## V8 Upgrade: Self-Debiased Crowd + Provider-Clean Revisions + Exact Curve Calibration

Auditing 453 settled 180 MW days (`2026-11-23..2028-02-18`), 95 live revision days, 59 rich winter forecast/notice days, and 18 exact piecewise-cleared `day_ahead_curves` days (`2027-12-15..2027-12-31`) measured exact 180 MW total self-impact at **`λ_tot = λ_DA (0.00670) + λ_settle (0.01843) = 0.02513 EUR/MWh/MW`** and validated six upgrades over V7.5:
1. **Own-fill self-debiasing (`+0.0251·own_net_mw`):** Adding our settled `energy_mwh` (from `results`, strictly lag-2) back to `resid` and `crowd_health` stops our own 100–180 MW trades from eroding `crowd_base` (`r = -0.027 → +0.000..+0.010`, `MSE -11.1` on 22 active Dec 2027 trading days).
2. **Higher daily crowd weight (`LAM_DAY = 0.90` vs `0.75`):** Strictly improved `crowd_base` correlation in `4/4` quarters (`+0.119 → +0.124`, winter `+0.131 → +0.136`).
3. **Uncrowded curvature `da_res_curv` added to `HR7`:** Zero crowding (`rs = +0.009`) and stable across both halves (`H1 −0.041 / H2 −0.035` over 452 days) ahead of Spring/Summer 2028 solar peaks.
4. **Provider-clean (`f1+f2`) + dual-horizon (`1_9` & `1_17`) + 24h day-mean revisions:** `f3` revisions are 100% crowded (`rs = +0.348`), whereas `f1+f2` (`0.30·f1 + 0.70·f2`), clean solar (`0.40·f1 + 0.45·f2 + 0.15·f4`), and 24h day means (`day_rev_1_9 = +0.219` in 2028, `rev_solar_1_17 = −0.242` in summer 2027) preserve both winter wind/load and summer solar alpha (`60%` physics prior + `40%` adaptive Ridge, backward compatible with legacy rows).
5. **Calibrated all-outage 24h extension overhang:** `26/39` distinct winter outage events ending in `(ts-24h, ts]` were positive (`v7_err = +0.102`, slope `+0.013`); upgraded to `all_end_24h` at `+0.006 EUR/MWh/MW`, cap `+€14`.
6. **Exact-impact linear Kelly sizing (`15·|S|` for `|S| >= 1.5 EUR`, `da_hat ± 45 EUR` guard):** Lifted 384d Sharpe (`t = +2.98 → +3.23`), improved worst day (`−€325k → −€300k`), and added `+€378k` under `FB45`.

| Benchmark | V7.5 | **V8 (LIVE)** |
|---|---:|---:|
| 59 Winter 180 MW days (`FB26` / `FB45`) | `+€369k` / `−€98k` (`r=+0.125`) | **`+€1,223k` / `+€719k` (`r=+0.199`)** |
| 18 Exact piecewise-cleared DA curve days | `+€514.7k` (`+€30.3k/d`) | **`+€1,054.9k` (`+€62.1k/d`)** |
| 433-day full 180 MW base replay (no rev/notices) | `+€4,890k` (`t=+2.98`) | `+€4,932k` (`t=+2.97`, `worst=−€299k`) |

## V9 Final-Hour Upgrade (`May–Nov 2028` Blind-Leaderboard Summer–Autumn Dominator)

Autopsying the exact final-hour seasonal analog (`2027-05-15..2027-11-15`, 185 days at 180 MW) exposed a major structural summer bias in `E1 = EWM(resid)` alone: in summer, `E[phys | hour]` is `+€12..+€15/MWh` at midday (`09–13 UTC`) and `−€10..−€14/MWh` at night (`19–03 UTC`), so subtracting `phys` caused `E1` to bet opposite to `spread` every summer night (`−€400k+`) and miss midday rallies. V9 fixes this and optimizes for the blind final hour (`07:00–08:00 CET`, `May–Nov 2028`):
1. **Diurnal Physical Bias Recovery:** Adds `0.75 · EWM_30d(phys_dev)` (intraday shape only, strictly lag-2, `smooth = 0.35`) to `crowd_base` before computing `crowd_health` and orthogonal targets (`2027-08` flipped **`−€560k → +€114k`**!).
2. **Seasonal-Analog Cosine Kernel (`floor = 0.25, hl = 240d`):** Weights `HR7`, `DAY4`, and `rev_model` toward same-season days (learning Summer–Autumn 2028 from Summer–Autumn 2027 + fresh 2028 rather than Winter 2028).
3. **Summer-Clean Features:** Replaces `da_res_curv` (which flipped negative `−0.021` in May–Nov) with `eve_solar_drop` in `HR7` (`rs = +0.014`) and adds `day_min_util` (`v9f_err = +0.086`, H1 `+0.063` / H2 `+0.108`) to `DAY4`.
4. **Blind-Hour `HEALTH_FLOOR = 0.50`** (lifted 433d by `+€127k` and aligns with lower rival panic-pivoting once public rankings hide at `07:00 CET`).
5. **Coalesced All-History `rev_model`:** Coalesces `f1+f2` revision columns with legacy columns row-by-row so `rev_model` trains seasonally on ALL `150–300+` live revision days (never discarding Summer 2027 solar revisions `r = −0.242`!).

- **433-day Production Walk-Forward (base without revisions/notices):** V8 `+€4,931.6k` (`t = +2.97`, `FB45 +€2,911.8k`, worst `−€299k`) → **V9 `+€5,416.6k` (`+€12.5k/d`, `t = +3.25`, `FB45 +€3,287.8k`, worst `−€226k`, 11/11 consecutive positive months `2026-12..2027-10`)**.
- **Exact `May–Nov` 185-day analog:** V8 `+€1,900k` (`t = +1.92`, Aug `−€544k`) → **V9 `+€2,443k` (`t = +2.57`, Aug `+€114k`)**.
- **17 Exact Piecewise-Cleared Live DA Curve Days (with revisions + notices):** **`+€764.9k` (`+€45.0k/d`, worst `−€68.0k`)**, `fit_settlement` in `0.14s`, `plan_orders` in `32ms`, zero warnings.

## Caveats

- Built specifically for the **180 MW crowded phase** (`resid` tracking was negative in the 60 MW phase where virtual crowding was 3× smaller).
- Local replay charges linear self-impact (`0.0265` and `0.0450 EUR/MWh/MW`) rather than exact per-hour `day_ahead_curves` re-clearing, and does not model dynamic rival retaliation if competitors rapidly reverse their positions.
- Can still experience single-day drawdowns around `−€150k..−€200k` when large day-level weather surprises oppose the trailing crowd bias.

## Commands

- Walk-forward replay on local ledger: `uv run --locked python -m sfhackathon.strategy replay`
- Live read-only preview: `uv run --locked python -m sfhackathon.strategy preview`
- Deploy after committing: `python3 src/deploy_live.py COMMIT_SHA` (rollback to V3: `python3 src/deploy_live.py f0b3bba`).
