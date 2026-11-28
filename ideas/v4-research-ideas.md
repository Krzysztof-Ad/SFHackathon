# V4 Actionable Strategy Ideas (Based on V3 `f0b3bba` Offline & Curve-Impact Research)

All findings below were verified strictly point-in-time (`gate_utc = D-1 12:00 UTC`, `null != 0`, zero leakage) across both **2024 H1** (mean spread `−€5.98/MWh`) and **2024 H2** (mean spread `+€3.36/MWh`). Detailed evidence lives in `research/application/curves-balancing-and-thermal-notices.md` and `research/application/forecast-providers-and-renewables.md`.

---

## Priority 1 — Before Midnight (Phase 3: 60 MW) & 04:00 (Phase 4: 180 MW): Cap-Aware Ladder Sizing (`src/strategy.py:build_ladder_orders`)

### Key Finding
- **Virtual orders suffer double impact:** Exact curve clearing + 15-min settlement reverse-engineering shows a `+100 MW` buy shifts DA clearing up by **`€0.86/MWh` mean** (`€0.18` median, `€1.89` p90) AND shifts settlement down by **`~€1.84/MWh`** (`18.43 EUR/GW` balancing slope) → **`~€2.70/MWh` per 100 MW** (`~€4.87/MWh` mean round-trip at `180 MW`, exceeding V3's `€4.5` inner buffer!).
- **V3's static `LADDER_SPAN = 30.5` is too wide for 60 MW (and slightly too wide for 180 MW under normal crowding):** Because scoring is **total cumulative EUR**, putting outer rungs out at `±20..±35 EUR` leaves massive positive-EV capacity unfilled.
- **At 60 MW:** Tightening to **`BUFFER = 4.5, LADDER_SPAN = 10–14 EUR` (equal weights)** or **`LADDER_SPAN = 20 EUR` (front-loaded `10..1`)** beats V3 default by **+23% to +31% total EUR** (`+€3.59M–€3.84M` vs `+€2.92M` across 2024 at `FB1x`) and **still beats V3 by +14% to +20% even under 3× market crowding (`FB3x`)**.
- **At 180 MW:** A 1-rung block collapses under crowding (`−€280k` in H1 at `FB3x`), so a 10-rung ladder is essential. The best all-weather setting is **`BUFFER = 4.5, LADDER_SPAN = 20–24 EUR` (equal weights)** or **`LADDER_SPAN = 25–30 EUR` (front-loaded)**: **+8% to +16% more EUR than V3 at `FB1x`**, **#1 overall at `FB2x`**, and resilient at `FB3x`.

### Concrete Idea
Make `LADDER_SPAN` (and optionally rung weights) a function of the round's `max_mw` cap rather than a fixed `30.5`:
- `max_mw <= 60`: `span = 12.0` (equal) or `span = 20.0` (front-loaded linear weights `10..1`).
- `max_mw > 60` (`180 MW` phase): `span = 22.0` (equal) or `span = 28.0` (front-loaded); widen back to `30.5` only if live crowding diagnostics show `>2.5×` virtual settlement feedback.
- *(Note: Back-loaded ladders and wide `vol_scale` reduce worst-day drawdown sharply, but sacrifice total cumulative EUR — only use if explicitly risk-constrained, not for pure cumulative-EUR ranking.)*

---

## Priority 2 — High-Impact Missing Data Source: `thermal_notices` (`ending_12h_mw` & `ending_6h_mw`)

### Key Finding
- **80.1% of thermal outage events (`555/693`) get revised, and 88.1% of those (`489/555`) EXTEND `end_utc` by an average of `+16.1 hours`!**
- The DA auction takes `thermal_announced_mw` at face value (`corr = −0.9886` with PIT `unavail_gate_mw`), assuming units return on time. Consequently, **`th_err = thermal_available_mw − thermal_announced_mw` averages `−727 MW`** (negative in `78.2%` of hours), with **~52% (`−379 MW`) coming from post-gate outage extensions** and **~48% from intra-day thermal ramp derating**.
- **PIT feature `ending_12h_mw`** (sum of `unavailable_mw` for PIT outages whose announced `end_utc` falls in `[t − 18h, t]`) correlates **`−0.356 / −0.289 / −0.334`** with `th_err` and **`+0.065 / +0.033 / +0.164`** with `spread_eur_mwh` across 2023 / H1 / H2!
- **Tested directly on top of exact V3 (`f0b3bba`):** Adding PIT notice features lifted:
  - **2024 H1:** 1 MW `Auc +€1,199`, **Stressed-€5 `+€5,970`** (`+€19.2k → +€25.2k`), `th_err R² +0.131 → +0.212`.
  - **2024 H2:** 1 MW **`Auc +€4,631`** (`+€41.3k → +€46.0k`), **Stressed-€5 `+€3,423`**, `spread R² +0.0615 → +0.0758`, `th_err R² −0.016 → +0.180`.

### Concrete Idea
- Fetch `get_outage_notices()` on the cold path (or cached per delivery day — payload is tiny, 216 KB for 2 full years!).
- Strictly enforce the organizer's PIT rule: filter `published_utc <= gate_utc`, take **max `version` per `event_id` FIRST**, then compute `ending_12h_mw` (`end_utc` in `[t-18h, t]`), `ending_6h_mw` (`[t-6h, t]`), `unavail_gate_mw`, `unavail_revised_mw`, and `unplanned_active_mw` (`start - first_pub <= 48h`).

---

## Priority 3 — Zero-Cost Surgical Fixes & Free Features on Top of V3 (`src/strategy.py` & `src/live.py`)

1. **Remove `.fillna(0.0)` on intra-day ramps (`src/strategy.py:365-370`):** Preserving `NaN` at day boundaries (`h=0, 23`) immediately lifted exact V3 OOS by **`+€1,957` Auc1MW / `+€3,921` Stressed-€5 in H1** (`R² −0.0084 → +0.0069`) and lifted H2 `R² +0.0658 → +0.0693`. Also test adding 4 compact hourly curvatures (`hr_{res,load,solar,wind}_curv`, NaN-preserved: `+€3,917` H1 / `+€1,600` H2 `Str5`).
2. **Extract `m15_*_std` inside `compute_revisions_from_rows()` (zero extra API calls!):** V3 already fetches 15-min rows from `get_forecasts()`. On `age == "1h"`, compute intra-hour `std` for `wind`, `res`, `solar`, `load` (+ `m15_wind_f3_std`). `m15_wind_std` captures real-time wind gust outperformance (`R² = 0.29` vs hourly ramps) and lifted exact V3 OOS in **both** halves (`+€621 / +€2,401 Str5` in H1; **`+€3,479 Auc (t=+3.18)`** in H2 with 4 stds). Bump revision cache filename to `revisions_hourly_v4.parquet`.
3. **Fix live commodity lag & vintage overwriting (`src/live.py:416-443`):** Currently `sync_cold_path()` updates `live_commodities` *after* `play()` submits, and `ON CONFLICT(commodity, delivery_date) DO UPDATE` overwrites historical vintages used in background refits. Include `trade_date` in vintage storage (selecting latest `trade_date <= gate_utc` per day) and refresh commodities before submission when a new delivery day opens.
4. **Clean up `X_spread` noise & DA floor:**
   - Test clamping `pred_da = np.maximum(pred_da, 8.5)` (`DA <= 0` occurred `0/17,544` times; DA floor at `~€8.5–9.1/MWh` is predicted with `0.994–0.995` OOS AUC by `util <= 0.185`).
   - Test pruning noisy `rev_*_1_17` (`tD = -0.83 / +0.83` once `1_9` is included) and `load_*_diff_da` (negative OOS spread corr `-0.073 / -0.053`), fixing `rev_da_res_1_9` to actually apply `DA_WEIGHTS` instead of equal mean, and adding `wind_f1 - wind_f3` + `roll30_load_f2_err` (`-6.8% to -9.2%` load_f2 MAE).

---

## Priority 4 — Live Crowding Detector Using Our Reverse-Engineered Balancing Formula

### Key Finding
In zero-team history, `spread_15m` follows a tight physical law (**`R² = 0.9083`, `MAE = €12.18/MWh`**):
$$\text{spread}_{15m} \approx -0.31 + 2.59 \cdot \text{sign}(I) + 18.75 \cdot I, \quad I = \frac{\Delta \text{load} - \Delta \text{wind} - \Delta \text{solar} - 0.5 \cdot \Delta \text{thermal}}{1000\text{ MW}}$$
with a sharp ~€29/MWh median jump across `I = 0` (`−€13.59` vs `+€15.72`).

### Concrete Idea
Use this zero-team formula as a **live crowding thermometer** once Phases 3 & 4 hit (`60 MW` / `180 MW`):
- After each settled round, compute `live_excess_spread = actual_spread - zero_team_formula(realised_fundamentals)`!
- Any persistent divergence measures **net collective virtual MW from all competing teams** (at `~€18.4/GW` balancing impact + DA curve shift) — telling you immediately whether live crowding is `FB1x` (stay aggressive with tight `span = 12–22`) or `FB3x` (widen `span` to `30+` and harvest over-aggressive competitors!).

---

## Do NOT Add (Tested & Rejected OOS)
- **32 15-min slopes/convexities or 32 hourly ramp variants:** zero Jensen convexity (`+€0.11/MWh, t=+0.73`), 96% collinear on load/solar, overfits HGB in H2.
- **`m15_th_std` / `m15_th_slope`:** varies in only 2.7% of hours (`t = −0.13` H2).
- **1-rung full `180 MW` block (`LADDER_SPAN = 0`):** crashes to `−€280k` in H1 under `FB3x` crowding.
- **Unshrunk lagged error subtraction (`-1.0 * lag_err`):** degrades forecast MAE by `+5.5% to +30.4%`.
