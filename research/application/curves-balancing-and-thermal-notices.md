# Day-ahead curves, 15-minute balancing mechanics and thermal outage notices

**Analyzed 28 November 2026 on organizer archive v0.4.9 (`2023-01-01` to `2024-12-31`, 17,544 hourly rows / 70,128 settled 15-minute rows, zero-team baseline).** Strict point-in-time evaluation on **2024 H1** (`n=4,368`, train 2023 to `2023-12-31 12:00 UTC`) and **2024 H2** (`n=4,404`, train 2023+H1 to `2024-06-30 12:00 UTC`), tested directly on top of V3 (`src/strategy.py` at `f0b3bba`). Related notes: [[simulator-strategy]] · [[forecast-providers-and-renewables]] · [[auction-bidding-and-evaluation]] · [[call-auctions]] · [Data reference](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md).

## 1. Thermal outage notices (`thermal_notices`) and `th_err` alpha

- **Dataset audit:** `1,886` notice rows across `693` unique `event_id`s and `56` thermal `unit_id`s, **0 nulls**. Versions span `1..7` (`555 / 693 = 80.1%` of events have multiple versions).
- **Strong one-sided outage extension bias:** Of the `555` multi-version events, **`489` (88.1%) extended `end_utc`** vs only `66` shortened (mean extension **`+16.1 hours`**, mean `ΔMW = 0.0`). `74.9%` of notice rows are published after `start_utc` (live extensions / forced trips).
- **PIT reconstruction verified:** Reconstructing `unavail_gate_mw` strictly with `published_utc <= gate_utc` (taking max `version` per `event_id` **before** interval overlap) gives `thermal_announced_mw + unavail_gate_mw ≈ 33,925 MW` median (`corr = −0.9886`).
- **Decomposition of `th_err = thermal_available_mw − thermal_announced_mw`:**
  - Across 2023–2024, `th_err` averages **`−726.9 MW`** (`std = 806.2 MW`, negative in **`78.2%`** of hours; `corr(th_err, spread) = −0.172`).
  - **~52% (`−378.6 MW`, `corr = +0.748` with `th_err`)** is **post-gate outage extensions** (`-(unavail_final - unavail_gate)`), which deepen monotonically across the delivery day (`−292.7 MW` at `00 UTC` → `−444.2 MW` at `22 UTC`) as time since the D−1 noon gate elapses.
  - **~48% (`−348.3 MW`)** is **non-notice intra-day thermal ramp derating**, peaking sharply at morning load ramp (`06 UTC: −792.2 MW`, `07 UTC: −612.8 MW`) and evening solar drop (`15–17 UTC: −669.5 to −702.7 MW`) vs overnight (`22 UTC: −44.4 MW`).
- **Strongest PIT notice signal — scheduled-return overhang (`ending_12h_mw`):** Outages whose announced `end_utc` lies in `[t − 18h, t]` (`ending_12h_mw`) correlate **`−0.356 / −0.289 / −0.334`** with `th_err` across 2023 / H1 / H2 and **`+0.065 / +0.033 / +0.164`** directly with `spread_eur_mwh` (because the DA auction assumes units return on time while 88% of revised outages extend by ~16h). `ending_6h_mw` (`[t − 6h, t]`) shows `r(th_err) = −0.245 / −0.213 / −0.265` and `r(spread) = +0.026 / +0.031 / +0.106`.

**Incremental OOS test directly on exact V3 (`50/50 Ridge+HGB`, 1 MW replay, `BUFFER=4.5`):**

| Split | Model | `th_err` OOS R² / MAE | `spread` OOS R² / corr | 1 MW Auc P&L | 1 MW Stressed-€5 P&L |
|---|---|---:|---:|---:|---:|
| **2024 H1** | `V3_only` | +0.1313 / 594.0 | −0.0084 / +0.1557 | +€38,704 | +€19,231 |
| **2024 H1** | **`V3 + AllNotices(12)`** | **+0.2124 / 553.9** | **−0.0001 / +0.1707** | **+€39,903 (+€1,199)** | **+€25,201 (+€5,970)** |
| **2024 H2** | `V3_only` | −0.0164 / 616.6 | +0.0615 / +0.2492 | +€41,336 | +€23,417 |
| **2024 H2** | **`V3 + AllNotices(12)`** | **+0.1800 / 549.7** | **+0.0758 / +0.2758** | **+€45,967 (+€4,631)** | **+€26,840 (+€3,423)** |

**Verdict:** Calling `get_outage_notices()` (cold-path / pre-round cache, tiny payload) and adding PIT notice features — led by `ending_12h_mw` and `ending_6h_mw` — adds **+€3.4k to +€6.0k/half-year per 1 MW in stressed P&L** across **both** 2024 halves.

## 2. Reverse-engineering the 15-minute settlement / balancing mechanism

- **Exact DA curve engine verified:** Re-clearing `day_ahead_curves` with zero team orders reproduced **`17,532 / 17,532` hours** with **`max |err| = 0.0000 EUR/MWh`**.
- **Hourly DA schedule drives 15-min settlement:** Computing 15-minute physical imbalance against the **hourly** DA-weighted schedule (`net_imb_hr = d_load - d_wind - d_solar - d_th`) achieves **`r = +0.9414`** with `spread_15m` (vs `+0.9197` against `outlook_15m`).
- **Discovered empirical settlement pricing structure (`N = 70,128` quarter-hours, consistent across 2023, 2024 H1, and 2024 H2):**
  - Pure DA curve re-clearing (`P_curve(net_imb_hr) - P_DA`) explains only **`R² = 0.634`** (`MAE = 26.41 EUR/MWh`). The actual balancing price is **much steeper than the DA curve alone**.
  - **Component slopes (`R² = 0.9087`, `MAE = 12.34 EUR/MWh`):** `load = +21.07`, `-wind = +19.05`, `-solar = +19.45`, **`-thermal = +9.92 EUR/MWh per GW`** (thermal unavailability enters with ~`0.5×` the marginal weight of load/wind/solar!).
  - **Combined curve + balancing penalty (`H-B4`, `R² = 0.9081`, `MAE = 12.79`):** `spread_15m ≈ -5.45 + 0.50 · ΔP_curve(net_imb) + 13.35 · max(imb, 0) + 14.92 · min(imb, 0)` (in GW).
  - **Symmetric ~18.7 EUR/GW slope + discontinuous step around zero imbalance:** Using `net_imb_half_th = (d_load - d_wind - d_solar - 0.5·d_th)` gives **`R² = 0.9083` (`MAE = 12.18`)**, `const = -0.31`, **`b_short = +18.69 EUR/GW`**, **`b_long = +18.83 EUR/GW`**, plus a clear **zero-crossing step**: near zero (`|imb_no_th| <= 0.5 GW`), median `spread_15m` jumps from **`−€13.59/MWh`** on `[-0.5, 0)` to **`+€15.72/MWh`** on `(0, +0.5]`!
  - **Short vs long asymmetry:** Outside the ~€9 DA floor, overall slopes are nearly symmetric (`b_short ≈ +17.6–18.7`, `b_long ≈ +18.8–19.4 EUR/GW`, slight extra downward weight on long). At the **`DA <= 15 EUR` floor**, upward slope is steeper (`b_short = +20.15` vs `b_long = +15.49 EUR/GW`). `realised_15m` spans `−€276.99` to `+€437.01/MWh`.
- **Virtual-order double impact per 100 MW:**
  - A `+100 MW` marketable virtual buy shifts DA clearing up by **`€0.86/MWh` mean** (`€0.18` median, `€1.89` p90), AND because physical dispatch over-schedules by `+100 MW` (creating `−100 MW` real-time imbalance), settlement shifts **down** by **`~€1.84/MWh`** (`2.14×` mean DA shift, `10.1×` median!).
  - **Total round-trip self-impact:** **`~€2.70/MWh` per 100 MW mean** (`€3.73` p90) → **`~€1.62/MWh` at 60 MW** and **`~€4.87/MWh` at 180 MW** (exceeding V3's `€4.5/MWh` inner buffer!).

## 3. True `day_ahead_curves` 60 MW & 180 MW ladder simulation (V3 OOS 2024)

### 3A. DA curve price-impact map (`|ΔP_DA|` across all 8,772 settled 2024 hours)

| Marketable Shock | Mean | Median | p75 | p90 | p95 | p99 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| `±20 MW` | €0.17 | €0.00 | €0.00 | €0.46 | €0.97 | €2.87 | €20.60 |
| `±60 MW` | €0.51 | €0.00 | €0.44 | €1.27 | €2.19 | €8.03 | €25.23 |
| `±180 MW` | €1.52 | €0.53 | €1.38 | €2.90 | €6.74 | €19.32 | €33.33 |

Steepest DA impact regimes at `180 MW` occur at the **transition band `15 < DA <= 60` (`mean €2.39, p90 €11.20/MWh`)** and **`100 < DA <= 150` (`mean €2.12, p90 €4.75/MWh`)** (utilization `0.40–0.48`), whereas the `DA <= 15` floor (`p90 €0.05`) and mid-stack `60–100` (`p90 €1.75`) are deep and flat.

### 3B. Exact curve-cleared ladder leaderboard (V3 OOS, 2024 H1 + H2)

Evaluated with exact DA step-curve clearing (`C0`) AND empirical virtual settlement feedback `ΔP_settle = −m · 0.01843 · Q_fill` for **`FB1x`** (solo team), **`FB2x`** (2× crowded), and **`FB3x`** (3× crowded):

| Policy | H1 `C0` | H1 `FB1x` | H1 `FB2x` | H1 `FB3x` | H2 `C0` | H2 `FB1x` | H2 `FB2x` | H2 `FB3x` | Avg DA Imp | **H1+H2 `FB1x`** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `V3_20MW_1r_b4.5` | +€822k | +€795k | — | — | +€834k | +€809k | — | — | +€0.17 | +€1,604k |
| `60_b4.5_s30.5_V3def` | +€1,560k | +€1,468k | +€1,377k | +€1,286k | +€1,524k | +€1,457k | +€1,389k | +€1,321k | +€0.39 | **+€2,925k** |
| **`60_b4.5_s8_eq`** | +€2,049k | **+€1,862k** | **+€1,675k** | **+€1,488k** | +€2,143k | **+€1,976k** | **+€1,809k** | **+€1,641k** | +€0.49 | **+€3,838k (+31%)** |
| **`60_b4.5_s14_eq`** | +€1,925k | +€1,770k | +€1,615k | +€1,461k | +€1,950k | +€1,820k | +€1,690k | +€1,560k | +€0.47 | **+€3,590k (+23%)** |
| **`60_b4.5_s20_frontL`** | +€1,969k | +€1,807k | +€1,645k | +€1,484k | +€2,015k | +€1,876k | +€1,737k | +€1,598k | +€0.46 | **+€3,683k (+26%)** |
| `180_b4.5_s0_1r` *(cliff risk!)* | +€5,944k | +€3,869k | +€1,795k | **−€280k** | +€6,392k | +€4,403k | +€2,414k | +€425k | +€1.47 | +€8,273k |
| `180_b4.5_s30.5_V3` | +€4,301k | +€3,512k | +€2,723k | +€1,934k | +€4,233k | +€3,649k | +€3,065k | +€2,480k | +€1.12 | **+€7,161k** |
| **`180_b4.5_s10_eq`** | +€5,461k | **+€3,933k** | +€2,405k | +€878k | +€5,728k | **+€4,400k** | +€3,073k | +€1,746k | +€1.37 | **+€8,333k (+16%)** |
| **`180_b4.5_s22_eq`** | +€4,795k | +€3,760k | **+€2,726k** | +€1,692k | +€4,803k | +€3,997k | **+€3,191k** | +€2,386k | +€1.23 | **+€7,757k (+8%)** |
| **`180_b4.5_s30_frontL`** | +€4,988k | +€3,836k | +€2,683k | +€1,531k | +€5,078k | +€4,134k | **+€3,191k** | +€2,248k | +€1.23 | **+€7,970k (+11%)** |

- **Key insight:** Because the competition maximizes **total cumulative EUR** (not EUR/MWh), V3's static `LADDER_SPAN = 30.5` is **too wide at 60 MW** (outer rungs at `±20..±35` sit mostly unfilled while inner rungs earn `+€12–15/MWh` net even after full `FB1x`!). Tightening `LADDER_SPAN` to **`10–14 EUR`** (or **`20 EUR` front-loaded**) at **60 MW** dominates V3 default by **+23% to +31% at `FB1x`** and still beats it by **+14% to +20% even at `FB3x`**!
- At **180 MW**, a naive 1-rung block (`s0`) collapses under crowding (`−€280k` in H1 at `FB3x`), proving a 10-rung ladder is **mandatory**. The all-weather sweet spot at **180 MW** is **`BUFFER = 4.5, LADDER_SPAN = 20–24 EUR` equal-weight** (or **`25–30 EUR` front-loaded**): `+8% to +16%` more EUR than V3 default at `FB1x`, #1 overall at `FB2x`, and resilient at `FB3x`.
- **Back-loading and `vol_scale` widening** improved `EUR/MWh` and cut worst-day drawdown (e.g., `180MW_b8_s55_volSc_bL` cut H2 worst day from `−€201k` to `−€44k`), but sacrificed total cumulative EUR by leaving too much volume unfilled.

## Open hypotheses for live validation
1. Measure actual live virtual crowding multiplier (`FB1x` vs `FB2x–FB3x`) after midnight (`60 MW` phase) by comparing live settled spreads against zero-team `net_imb_half_th` predictions (`R² = 0.908` baseline), and pick `LADDER_SPAN` accordingly before 04:00 (`180 MW`).
2. Verify whether combining `thermal_notices` (`ending_12h_mw`, `ending_6h_mw`) + `m15_wind_std` + NaN-preserved ramps stacks additively in V4 OOS replay.
