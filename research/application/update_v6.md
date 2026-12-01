# Forensic breakthrough audit (V6): what the top 2–3 teams found in the data

**Analyzed 29 November 2026 (~05:45 CET)** on the full organizer archive v0.4.9 (`2023-01-01` to `2024-12-31`, 17,544 hourly rows / 70,128 quarter-hours, all 9 tables) and the live-period leader attribution files on disk ([top-three-2026-04-11.csv](../methods/v3-highs/top-three-2026-04-11.csv), [full-physical-cash.csv](../methods/public-pattern-forward/full-physical-cash.csv), [february-noon.csv](../methods/v3-highs/february-noon.csv), [late-february-and-march.csv](../methods/v3-highs/late-february-and-march.csv), [exact-period.parquet](../methods/strong-v3/exact-period.parquet)). Related notes: [[application/v3-tight-ladder-and-tilt]] · [[application/top-three-public-returns]] · [[application/v3-profits-during-highs]] · [[application/forecast-providers-and-renewables]] · [[application/curves-balancing-and-thermal-notices]].

## Who broke away (April 2026 → March 2027)

Comparing the official April 11, 2026 standings ([top-three-2026-04-11.csv](../methods/v3-highs/top-three-2026-04-11.csv)) with Round 815 on simulated March 25, 2027 ([Team ideas](../../docs/ideas/index.md#L63)):

| Team | Apr 11, 2026 | Mar 25, 2027 | Gain over interval |
|---|---:|---:|---:|
| **Meow** | #9 (€0.91M) | **#3 (€3.06M)** | **+€2.15M** (largest jump in field) |
| **Els Quantre Fantàstics** | #1 (€1.70M) | **#1 (€3.47M)** | **+€1.77M** |
| **Gaians** | #2 (€1.65M) | **#2 (€3.08M)** | **+€1.43M** |
| **2Good2BeTrue** | #3 (€1.46M) | #11 (€1.97M) | +€0.51M |

Meanwhile `gex` and `aLLMighty aLLMonds` — who had traded heavily correlated static directional books alongside `Els` in Feb–Mar 2026 (`r = 0.80–0.85`) — dropped off the podium once the `180 MW` phase crowded naive public signals.

---

## 1. Hidden nonlinear provider bias curves (invisible to linear `s_hat_coef.csv`)

Our live linear tilt ([s_hat_coef.csv](../methods/live-highs/s_hat_coef.csv)) puts linear weights on `dW0..3`, `dS0..3`, `dL0..3`, `wlev`, `slev`, `util`, and `h0..h23` — with **no nonlinearity and no seasonality**. The archive reveals three massive, repeatable structural patterns that linear models completely miss:

### A. Wind error is an inverted parabola in capacity factor (`w_cf`), and `wind_f1` vs `wind_f4` flip sign by 1,900 MW

| `w_cf` (`da_wind / wind_installed_mw`) | Mean `W_err` (`% cap`) | `f1_err` | `f2_err` | `f3_err` | `f4_err` | Mean spread |
|---|---:|---:|---:|---:|---:|---:|
| Calm (`≤ 0.056`) | `+47 MW` (`+0.31%`) | `+214` | `−345` | `+45` | `−347` | **+€9.8/MWh** |
| Mid-wind (`0.229–0.285`) | **`+1,034 MW` (`+6.85%`)** | `+1,224` | `+539` | `+1,113` | `+675` | **−€10.9/MWh** |
| High wind (`> 0.455`) | `+196 MW` (`+1.26%`) | **`−122`** | `+793` | `+465` | **`+1,206`** | **+€1.2/MWh** |

- Because `spread` goes `+9.8 → −10.9 → +1.2`, a linear `wlev` term (`beta = −0.88` in `s_hat_coef.csv`) sees almost zero slope.
- The DA auction weights `wind_f1` at `66.5%` and `wind_f4` at `7.0%`, yet `f1 − f4` flips by **1,900 MW** from calm (`−561 MW`) to high wind (`+1,328 MW`).
- Replacing linear wind with cubic splines in `%` capacity factor (`Spline(f1..4_cf)`, trained 2023 → tested 2024) **nearly doubled OOS wind R²** from `+0.0169` (`r = +0.1568`) to **`+0.0316` (`r = +0.2013`)**.

### B. Solar error flips sign at high sun (`s_cf > 0.52`) and scales with growing installed capacity

| Daylight `s_cf` (`da_solar / solar_installed_mw`) | Mean `S_err` (`% cap`) | `f1_err` | `f2_err` | `f3_err` | `f4_err` | Mean spread |
|---|---:|---:|---:|---:|---:|---:|
| Mid-sun (`0.254–0.446`) | `−313 to −372 MW` (`−2.2% to −2.6%`) | `−140..−341` | `−398..−419` | `−407..−434` | `−346..−377` | **+€4.5 to +€7.0** |
| High sun (`0.521–0.612`) | `+5 MW` (`+0.04%`) | `−141` | `+96` | `+9` | `+248` | **−€7.8/MWh** |
| Peak sun (`> 0.612`, spring/summer midday) | **`+166 MW` (`+1.14%`)** | **`−497`** | **`+565`** | **`+437`** | **`+773`** | **−€7.8/MWh** |

- At peak sun, `solar_f1` over-forecasts by `+497 MW` while `solar_f4` under-forecasts by `−773 MW` (`1,270 MW` divergence).
- `solar_installed_mw` grew **`+40%`** from 2023 to 2024 (`11.8 → 16.5 GW`). By late 2026 / Spring 2027, models parameterized in **% capacity factor** automatically scale this high-sun flip to `2,000+ MW`, while MW-trained linear models miss it.

### C. Load error has a massive deterministic 12-month seasonal wave (`2024 OOS R² = +0.118`, `r = +0.347`)

Across both 2023 and 2024, `load_err = demand_mw − da_load` repeats almost identically by month:

- **Nov–Jan:** `+420 to +607 MW` (`+€8 to +€12/MWh` bullish bias)
- **Feb–May:** `−254 to −605 MW` (`−€5 to −€12/MWh` bearish bias)
- Individual providers lock in year-over-year at **`r = +0.920 to +0.991`** across 12 months (`load_f2`: `1,867 MW` seasonal amplitude, `r = +0.991`; `load_f4`: `1,468 MW` diurnal amplitude, `r = +0.992`, plus a `−15m` phase lag worth `23.2 MW` RMSE).
- Gate-visible `load_f2 − load_f1` mirrors the flip directly (`−300 to −520 MW` in Nov–Feb vs `+360 to +556 MW` in Mar–May in both years).
- Because `s_hat_coef.csv` has **zero seasonal/month terms**, its linear load channel had **2024 OOS `R² = −0.0054` (`r = −0.0235`)** instead of **`R² = +0.1183` (`r = +0.3467`)**.

---

## 2. The exact live `day_ahead_curves` X-ray and settlement conservation law

Verified on all 8,772 settled hours of 2024 (zero-team archive):

1. **Exact physical supply stack identity:**
   - `(max_supply − supply_at_€0) == thermal_announced_mw` with **`mean diff = 0.0 MW, sd = 0.0 MW, r = 1.00000`**.
   - `supply_at_€0 == da_wind + da_solar` (`r = 0.99999`, `sd = 14.0 MW`).
2. **Exact hourly settlement conservation law (`R² = 0.934` across 2023, 2024 H1, and 2024 H2):**
   $$S^{\text{phys}}_t = 0.01963 \cdot \bigl(\varepsilon_{\text{load}, t} - \varepsilon_{\text{wind}, t} - \varepsilon_{\text{solar}, t} - 0.50 \cdot \varepsilon_{\text{th}, t}\bigr)$$
   with slope `19.62 / 19.65 / 19.62 EUR/MWh per GW` across 2023 / 24H1 / 24H2.

**Hypothesis on why only 2–3 teams crushed Phase 4 (`180 MW`):**
- In live play, every settled round releases `day_ahead_curves` containing **all 21 teams' virtual orders**. Subtracting the deterministic physical stack from yesterday's released live curves directly exposes the **aggregate rival virtual order book (volumes and price levels)** in every hour.
- Simultaneously, subtracting `S_phys` from realized `spread` strips out **93.4% of weather noise**, yielding a high-SNR measurement of pure rival virtual-flow impact (`R_rivals = spread − 0.01963 × net_imb + γ × Q_us`) that detects regime shifts within **5–7 rounds** instead of 50+ rounds.
- In Mar–Apr 2026 ([exact-period.parquet](../methods/strong-v3/exact-period.parquet)), midday `11–17 UTC` spreads averaged **`+€11 to +€25/MWh`**, training most teams to buy midday. When 21 teams hit `180 MW` in Nov 2026–Mar 2027, midday flipped to **`−€15 to −€32/MWh`**. Teams using the curve/residual X-ray could flip within days instead of absorbing a `−€725k` drawdown.

---

## 3. Three uncrowded physical feeds omitted from `outlook_hourly` (and `s_hat_coef.csv`)

1. **Pre-gate forecast revisions (`−9h → −1h` and `−17h → −9h`):**
   - `rev_res_da_1_9` correlates **`+0.167 / +0.162 / +0.198`** with spread across 2023 / 24H1 / 24H2 (`day_rev_res_1_9`: `+0.142 / +0.119 / +0.181`).
   - Generative check on `forecasts` (`2.5M` rows): `load_f1/f2/f4` have `corr(e(-1h), e(-9h)) = 0.991–0.995` with **post-gate extrapolation slopes `b(1−9) = +0.95 to +1.27` PLUS `b(9−17) = +0.49 to +0.73`**. Providers converge slowly toward truth while the DA auction prices 100% off `-1h` without extrapolating velocity.
2. **Planned vs forced `thermal_notices` overhang + nuclear extension hazard:**
   - **Planned outages (`lead > 48h`, `n = 474`) extend `73.4%` of the time by `+18.1h` on average** (vs forced outages `+1.6h`). Big nuclear units (`NUC02–NUC06`, `1,440–1,660 MW` each) average **`+13 to +33h`** of extension.
   - Strictly PIT `tn_ending_12h_mw` and `tn_ending_24h_mw` correlate **`−0.29 to −0.36`** with `th_err` across all 3 periods and **`+0.164 to +0.177`** directly with spread in `2024 H2`.
   - The non-notice half of `th_err` (`−352 MW` mean) is strongly driven by hourly residual-load ramps (`r = −0.523` with `da_res_bwd`, peaking at `−794 MW` at `06 UTC` and `−710 MW` at `17 UTC`).
3. **15-minute intra-hour wind turbulence (`outlook_15m`):**
   - `m15_wind_f3_std` correlates **`−0.110 / −0.051 / −0.104`** directly with spread across 2023 / 24H1 / 24H2 and is completely invisible to `outlook_hourly` models.

---

## 4. Direct scoreboard evidence on leader execution

- **Oct–Dec 2025 (74 releases, [full-physical-cash.csv](../methods/public-pattern-forward/full-physical-cash.csv)):** `Els`'s daily return correlated **`+0.722`** with untrailed `Full V5` (`Full V5: +€513.8k`, `gex: +€553.1k`, `Els: +€353.1k` vs our passive V3 `+€148.4k` on `2.6×` lower MWh turnover).
- **March 2–3, 2026 ([late-february-and-march.csv](../methods/v3-highs/late-february-and-march.csv)):** `Els`, `gex`, and `aLLMighty` **all earned `+€150,253.35` and `+€43,075.20` to the cent** — proving 100% full-cap marketable shorts (`−60 MW` every hour), while passive V3 averaged `−29 MW` and missed €85k on March 2 alone.
- **Extreme tail days in 2023–2024:** 9 of the 12 worst crash days (`−€83` to `−€120/MWh`) fell in Feb–May (`8/12` already had deeply negative `D−1` morning spread `−€11` to `−€54`), while 11 of the 12 biggest surge days (`+€65` to `+€129/MWh`) fell in Sep–Feb (`10/12` already had `D−1` morning spread `+€15` to `+€79` plus large positive `rev_res` and thermal extensions).

---

## 5. Ruled-out dead ends (verified on 2023–2024 archive)

- **Commodity forward-curve slopes (`gas/coal slope_30d`, raw `r = +0.20..+0.22` in 2024):** Pure seasonal proxy — after controlling for `sin/cos(doy)`, partial correlation with spread drops to **`+0.026`**.
- **Year-over-year weather calendar replay:** `YoY corr(2023, 2024)` on daily spread is **`+0.0023`** (weather is independent; only the **provider bias curves** repeat YoY).
- **Holiday (Christmas / New Year) load-error anomaly:** No consistent sign between 2023 and 2024.
- **Quarter-hour price convexity:** Negligible (`q0..q3` mean spreads are `−0.56, −1.03, −1.65, −1.90 EUR/MWh`).

## Open hypotheses for immediate desk testing

1. **Test live `day_ahead_curves` rival-book subtraction on `ledger.sqlite3`:** Compare released 180 MW live `day_ahead_curves` against `(da_wind + da_solar + thermal_announced_mw)` to verify whether rival virtual volume and price clusters can be extracted directly at `D−2` / `D−1` settlement.
2. **Test nonlinear `w_cf` / `s_cf` provider splines + 12-month load bias + revisions + planned `thermal_notices` on `180 MW` `ledger.sqlite3`:** Verify which channels remain uncrowded (positively correlated with `spread` *after* rival offset) on actual settled 180 MW rounds (`2026-11-23` onward).
