# V3 execution audit, weather-to-price transmission, and uncertainty sizing

Before Phase 3 (00:00–04:00 CET, 30s rounds, 60 MW / 10 rungs per side) and Phase 4 (04:00–08:00 CET, 20s rounds, 180 MW / 10 rungs per side), we audited the gap between the active live writer (`f0b3bba`), the `main` candidate, and the research backlog through simulated early June 2025. Proven, zero-regret execution fixes are marked **Good** in [ideas.md](../../ideas.md); below we synthesize how weather forecasts (especially sunny/windy high-renewable regimes) transmit into Day-Ahead clearing vs. subsequent 15-minute settlement prices, how provider dispersion affects bid sizing, and which open hypotheses still require offline ablation. [Current strategy](../../current.md) · [[simulator-strategy]] · [[auction-challengers]] · [[forward-model-desk]] · [[forecast-providers-and-renewables]] · [[curves-balancing-and-thermal-notices]]

## Live release gap and directional attribution

The production writer continues to run pinned V3 release `f0b3bba` as its 20 MW baseline and fallback rather than `HEAD` on `main`:

- **Strong baseline, but missing `main` execution fixes.** Across 35 fully settled simulated days from March 11 to April 14, 2025, `f0b3bba` earned **€344,273** at 20 MW per side (26 winning days, €28,716 maximum daily drawdown; sells earned +€368,628 and buys lost −€24,354, with buys turning +€1,594 positive on April 1–14). Three bounded live trials of the physical-error challenger on May 28, June 1, and June 4 gained **+€542.52** over equal-size V3 across their rotating six-hour slices (`forward-model-desk.md`). Meanwhile, `f0b3bba` still predates the pre-bid `get_round_data(D−2, D)` gate read (`63c98e6`), the `.bfill()` removal in `attach_commodities()`, and the `main` multi-rung conditional-limit / trailing-spread candidate (`a653027`).
- **Why ad-hoc quote-midpoint recentering trailed V3 while decomposed DA + physical errors worked.** Shifting both `f0b3bba` limits by half the 168-hour median `(settlement − midpoint)` error gained only €165 across March 30–April 15 at 1 MW and trailed pinned V3 by €107.95 across the three-book live trial on April 27–May 1 (−€541.47 vs −€433.52; [[auction-challengers#three-live-calibration-books-against-pinned-v3]]). By contrast, combining the corrected clearing model with two-stage physical error forecasts (`load`, `wind`, `solar`, `thermal` blended 50/50 with V3 spread) earned **€66,044 versus €17,991 for V3** on April 12–May 10 and **€84,310 versus €63,394** on May 16–28 at 20 MW ([[forward-model-desk]]).

## How weather forecasts drive clearing versus subsequent settlement prices

In this market, "good weather" (strong wind and bright sunshine -> high renewable output and low residual load `da_res = load − wind − solar`) does **not** move Day-Ahead clearing (`C`) and subsequent 15-minute Settlement (`R`) symmetrically. Combining the exact balancing reverse-engineering (`R² = 0.908`, `~18.75 EUR/GW` slope plus a `~€29/MWh` median jump across zero imbalance; [[curves-balancing-and-thermal-notices]]) with the provider audit ([[forecast-providers-and-renewables]]) reveals five distinct weather-to-price channels:

### 1. The Day-Ahead floor (`~€8.5–€9.1/MWh`) vs. plunging negative settlement (`−€231/MWh`) in sunny/windy weather

- **Asymmetric floor:** Across all `17,544` archived hours, zero-team Day-Ahead clearing **never** went negative (`0.00%` of hours `<= €0`), hitting a hard structural floor around **`€8.5–€9.1/MWh`** whenever `util = da_res / thermal_announced_mw <= 0.185` (`0.994–0.995` OOS AUC) with an ultra-deep, flat DA order book (`p90 |ΔP_DA| = €0.05` at 180 MW).
- **Unbounded downward settlement:** Realised hourly settlement **does** plunge deeply negative during renewable surpluses, rising from **`4.0%` of hours (2023)** to **`7.6%` (2024 H1)** and **`11.3%` (2024 H2)** (down to `−€231.07/MWh` hourly / `−€276.99/MWh` 15-minute) as solar capacity expanded `+39.9%` (`11.81 → 16.52 GW`) and wind `+13.3%` (`14.17 → 16.05 GW`).
- **Trading implication (especially for simulated Summer 2025):** In the three highest-renewable / lowest-residual-load deciles (`D1–D3`), `C` is trapped at or above `~€9/MWh` while any positive solar/wind surprise triggers steep negative curtailment pricing in `R`, producing a persistent **`−€4 to −€13/MWh` negative mean spread**. Linear `da_ridge` in [src/strategy.py](../../src/strategy.py) can extrapolate `pred_da` below `€8.5/MWh` on extreme sunny/windy midday hours (causing sell limits to sit too low or buy limits to look falsely cheap). Adding an explicit low-utilization hinge `max(0, 0.20 − util)` in `xd`/`xs` — and checking settled 2025 `live_market` rows before clamping `pred_da` near the floor — directly targets this curtailment asymmetry as the live clock enters June–August 2025.

### 2. Regime-dependent wind under-forecasting (`wind_f1` makes windy days settle even cheaper than DA expects)

- **Fleet bias concentrated in the DA-dominant provider:** All four wind providers under-forecast wind on average (`−453 to −499 MW`), but **`wind_forecaster_1` (`−654 to −679 MW`)**, which drives **~63.5–66.5% of Day-Ahead clearing**, under-forecasts wind roughly `3×` more severely than `wind_forecaster_2` (`−144 to −281 MW`) and `wind_forecaster_4`.
- **Strong nonlinearity across wind speeds:**
  - **Calm / Dunkelflaute (`wind <= 1.93 GW`):** `f2` and `f4` flip to **over-forecasting** wind (`+219 to +323 MW`), so realised wind falls short of optimistic providers and settlement squeezes upward (`D10` residual-load decile averages `+€3.4 to +€25.4/MWh` positive spread).
  - **Breezy / windy weather (`1.93–3.75+ GW`):** `f1` and `f3` blow out to **`−803 to −891 MW` under-forecast** while `f2/f4` stay nearly unbiased. Because DA clears primarily off `f1`, windy hours systematically deliver **hundreds of MW more wind than scheduled in DA**, pushing `R` below `C` at `−€19.05/MWh` per extra GW (`wind_f1 − wind_f3` alone earns `Sharpe 2.58–2.72` OOS across every 2024 split). Even intra-hour 15-minute wind gustiness (`m15_wind_std`) predicts positive wind outperformance and lower settlement (`+€3,479` OOS at 1 MW in 2024 H2).

### 3. Pre-gate weather-front momentum (`−9h → −1h` revisions) is unpriced in Day-Ahead

- **Physical weather inertia:** When a weather update between `−9h` (`03:00 UTC`) and `−1h` (`11:00 UTC`) revises wind or solar **upward** by `+100 MW` (improving weather), actual generation continues to beat the `−1h` forecast by a further **`+32..+66 MW` (wind)** and **`+73..+93 MW` (solar)**.
- **Zero DA extrapolation:** The Day-Ahead auction prices `~100%` off the static `−1h` level and ignores the `−9h → −1h` trajectory. Consequently, an upward renewable revision (`rev_res_1_9 < 0`) depresses subsequent settlement relative to DA by **`−9 to −17 EUR/MWh` per GW** (`tD = +3.3`, standalone Sharpe `3.2–7.0`). Note that `−17h` adds negligible incremental spread alpha once `−9h` is included (`tD = ±0.83`), and `wind_f3` has near-zero revision momentum (`tD < 0.8`), explaining why weighting `−9h → −1h` revisions by `DA_WEIGHTS` vs. momentum providers (`f1, f2, f4`) improves `S15` stressed P&L by `+36%` (`ideas.md`).

### 4. The sunny-day "duck curve" sunset trap (`15:00–18:00 UTC` thermal ramp derating)

- **Good sunny weather flips sign at sunset:** Abundant midday sun (`10:00–14:00 UTC`) depresses midday `R − C`, **but** creates a steep late-afternoon upward net-demand ramp (`15:00–18:00 UTC`) as `16+ GW` of solar fades while demand stays high.
- **Hidden physical mechanism:** Thermal plants forced down at midday suffer severe real-time **ramp derating** during the evening climb — non-notice thermal unavailability jumps from `−44 MW` overnight to **`−670 to −703 MW` at `15:00–17:00 UTC`** (`total th_err ≈ −1,100 MW`; `corr(hr_res_bwd, th_err) = −0.352`), compounded by `solar_f4` systematically under-forecasting the `16–20 UTC` sunset drop (`−178 to −236 MW`). That combination drives sharp **positive** evening settlement spreads right on the steep `util 0.40–0.48` coal-to-gas curve cliff (`180 MW` DA impact `p90 = €4.75–€11.20/MWh`).
- **Proven V3 code fix:** `build_feature_matrices()` in [src/strategy.py](../../src/strategy.py) currently calls `.groupby(day_key).diff().fillna(0.0)` on ramps (`lines 367–372`), injecting fake zero ramps at `00:00` and `23:00 UTC`. Simply preserving `NaN` at day boundaries (or computing continuous `D−1 23:00 → D 00:00` ramps from `history_context`) plus adding four compact hourly curvatures (`hr_{res,load,solar,wind}_curv`) is already OOS-proven on V3 (`+€3,921` and `+€3,917` stressed-€5 in H1; `+€1,600` in H2; **do not** dump 32 noisy ramp/15m-slope columns, which overfit HGB).

## High-confidence execution and pipeline fixes

1. **Calibrate `BETA_EFF` down from `0.50` (~`0.25–0.30`) and decouple ladder spacing.** Lowering `beta_eff` on `center = da + spread / (1 − beta_eff)` matches live pass-through (`0.246`) and avoids negative-EV fills when `|S| > €12/MWh`, while keeping 10-rung offsets governed directly by `HybridOpt` / cap-aware `LADDER_SPAN` (`12–20 EUR` at 60 MW; `22–28 EUR` at 180 MW; [[curves-balancing-and-thermal-notices#3b-exact-curve-cleared-ladder-leaderboard-v3-oos-2024-h1--h2]]).
2. **Make the 25% trailing-spread blend fault-tolerant and outlier-safe.** Require `>= 18/24` finite pre-gate hours instead of `.all()` and winsorize hourly spreads before averaging; re-check a lower `0.10–0.15` trailing weight once `DA_v2` and two-stage physical lags are active.
3. **Backfill `live_revisions` in `sync_cold_path()`.** Fetch missing completed days one day at a time (`get_forecasts(d, d + 1d)`) off the hot path so 30s/20s rounds never leave `REVISION_COLS` (and 15m `std` features) `NaN` in background refits.
4. **Respect the 4-concurrent-request cap on pre-bid commodity refresh** and retain `PRIMARY KEY (commodity, delivery_date, trade_date)` in `live_commodities`.

## Forecaster disagreement and uncertainty-aware bid sizing

### 1. Current gap and physical price scaling

`wind_std`, `solar_std`, and `load_std` currently enter only `xs` (mean spread), while `plan_orders()` and `_split_cap_mw()` post `100%` of cap in uniform `10%` slices every hour. Across OOS quintiles `Q1 → Q5` of `resload_std` and daylight `solar_std`, `std(spread)` and `p90(|spread|)` rise monotonically by **`+30% to +63%`** in both 2024 halves (`solar_std` Q5 `p90(|spread|)` reaches `105.8–113.7 EUR/MWh`; [[forecast-providers-and-renewables#4-disagreement-price-floor-regimes-pit-autocorrelation--level-drift]]), scaled by local merit-order slope:
$$\sigma_{\text{fund}}(h) = \lambda(\text{util}_h)\sqrt{c_w \tilde{\sigma}_{\text{wind},h}^2 + c_s \tilde{\sigma}_{\text{solar},h}^2 + c_l \tilde{\sigma}_{\text{load},h}^2}$$

### 2. Critical trap: raw `wind_std` is collinear with `DA_WEIGHTS` alpha

Because Day-Ahead clearing weights `wind_forecaster_1` at `~63.5–66.5%`, our primary alpha `eq_wind − da_wind` (or `wind_f1 − wind_f3`) is large **only when `wind_std` is also large**. Cutting `cap_fraction` on raw `wind_std` throttles high-conviction outlier trades (`f2, f3, f4` tightly aligned against `f1`) alongside true four-station chaos. Separate **consensus dispersion** (dispersion across `f2, f3, f4` or quantile spread `σ_hat(h) = 0.5 * (q85 − q15)`) and drive sizing via `SNR_h = |S_hat(h)| / σ_hat(h)`.

### 3. Elastic rung-weight skewing vs. cumulative-EUR loss from flat cuts

Because rankings use **total cumulative EUR** (and back-loaded wide ladders `b8_s55_volSc_bL` cut H2 worst day from `−€201k` to `−€44k` at 180 MW only at the cost of lower total EUR; [[curves-balancing-and-thermal-notices]]), benchmark two targeted designs against front-loaded `HybridOpt` on 2024 curves and 101+ live 2025 days:
1. **SNR-tilted rung weights:** Stay front-loaded in normal/high-`SNR_h` hours, and shift weight from inner rungs `1–3` to outer rungs `6–10` **only** in bottom-quintile `SNR_h` / top-quintile `σ_fund(h)` chaos hours so extreme competitor clearing spikes still fill outer rungs.
2. **Asymmetric weather-regime tail protection:** Taper/widen **sells** only when high weather dispersion coincides with tight scarcity (`util > 0.42`, short-squeeze risk), and taper/widen **buys** when high renewable output/dispersion coincides with the curtailment floor (`util <= 0.22`, negative settlement risk).

## Other open research checks before Phase 4 (180 MW)

- **Live virtual crowding thermometer:** Compare settled Phase 3 (60 MW) spreads against the zero-team physical balancing formula (`spread_15m ≈ −0.31 + 2.59·sign(I) + 18.75·I`, `R² = 0.908`) to measure whether collective team virtual positions correspond to `FB1x` (keep tighter `span = 12–22`) or `FB2x–FB3x` (widen `span` toward `25–30` at 180 MW, since `180 MW` round-trip self-impact alone averages `~€4.87/MWh`).
- **Thermal outage overhang (`ending_12h_mw`, `ending_6h_mw`) on live 2025:** While `AllNotices(12)` lifted 2024 V3 stressed P&L in both halves (`+€5,970` H1, `+€3,423` H2), V4's survival-based outage feature trailed plain V4 across four March 2025 paper books (`−€172.58`); verify `ending_12h_mw` directly on the 101+ live 2025 days before adding `get_outage_notices()` to `live.py`.
- **Operational-only live guardrails & moderate (`2×–4×`) live sample weights:** Avoid hard short-horizon P&L stops that cut post-drawdown mean-reversion days; test moderate walk-forward live sample upweighting (`2×–4×`) given `0.834` adjacent-hour spread correlation.
