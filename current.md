# Current trading strategy

**Live since 03:28 UTC on 29 November (180 MW phase): per-hour signal positions.** The writer (release `194d353`) posts one marketable order per hour from the ladder profile: short 75–150 MW for 09–15 UTC and long 2–110 MW in the other hours, close to flat over the day. It has no ladder and no forecast tilt. The sizes fade the hour-of-day pattern that rivals still trade at three times the size: on 180 MW days settlement sits €15–19 below the day's mean around midday. On 58 walk-forward days the signal alone earned €3.9k–6.4k a day after our own settlement feedback (t = 1.4–1.75, worst day −€30k to −€60k); the installed blend with the observed profile earned €11.9k a day on 99 partly in-sample days. Refit and reinstall with `research/methods/live-highs/run.sh install_hour_block.py 10 150`; watch it with `hb_monitor.py`. [Finding and evidence](research/application/v3-tight-ladder-and-tilt.md#the-crowd-offsets-the-forecast-at-180-mw)

**De-risked at 03:21 UTC on 29 November.** The 180 MW phase reversed the replay: over the first 53 settled 180 MW days the profile lost about €725k and the team fell from 4th to 9th. Clearing minus center now correlates positively with the spread (fills are adversely selected, worst beyond €25), and the spread forecast has no edge in simulated December–January. The 180 MW profile entry therefore posts 36 MW per side around the plain V3 center (span 18, midday sell rule, no tilt, no lean) and parks the other 144 MW €400 away. Restore earlier settings with `make_profile.py` (see the evidence note). [What failed at 180 MW](research/application/v3-tight-ladder-and-tilt.md#what-happened-at-180-mw)

**Live since 02:42 UTC on 29 November:** release `194d353` (branch `live/v3-highs`) runs pinned V3 with a ladder profile read from `~/.local/state/sfhackathon/live/ladder.json` at every round. The profile keeps the V3 center model and changes execution: span 14 at 60 MW and 18 at 180 MW instead of 30.5, sell MW moved to the outer rungs for 10–15 UTC, and the center shifted by k × clip(Ŝ), where Ŝ blends an hourly and a day-level forecast of settlement minus clearing from gate forecasts (k = 1, clip €20 at both caps), plus a 7.5% pull of each hour's center toward the day's mean fair and a €5 lean of the day's centers per unit of yesterday's own net position over the cap (read from the round-data feed while bidding). On 349 days of exact re-clearing the tilt and ladder earned €1.38m more than native at 60 MW (paired daily t = 4.3) and €2.85m more on the 180 MW proxy (t = 3.2, €1.85m at twice the settlement feedback). December–February is slightly negative. The 180 MW figure uses 60 MW-era rival books. Actual 180 MW outcomes are reported below. Delete the profile file to post the native V3 book from the next round, or run `python3 src/deploy_live.py f0b3bba` to return to the pinned release. [Evidence, caveats and commands](research/application/v3-tight-ladder-and-tilt.md)

## Phase four, 180 MW

At 04:00 Prague time each submitted hourly side rose to 180 MW. Release `194d353` is active. The first five completed books lost €422,845. A size-limit promotion was reversed before it submitted a book. Rounds 705–707 had empty books during the restarts, and round 708 resumed at full size. The team requested full 180 MW availability.

Two books accepted at 04:09 Prague time earned €163,958 while the 180 MW spread multiplier was temporarily set to 1.5. The second added an estimated €48,879 over the original prices. The first book's profile-read time is unknown. A separate €5 bullish shift for the December 25–27 delivery days lost €129,339 in official cash and earned about €2,528 more than the unshifted shadow. Both temporary settings were restored to their original values.

At 04:15:28 Prague time the 180 MW profile moved one 18 MW buy from €22.50 below the hourly center to €0.01 below it for 06–17 UTC. The other rungs keep their existing prices. This trades a small part of the daytime long exposure inferred from Gaians' public returns. The previous 33 accepted books favored the change by €23,344, while the next 11 through January 8 lost €40,754 against the control. Compare actual fills with restoring the outer buy at the same centers before keeping the change. [Trial details](research/application/v3-tight-ladder-and-tilt.md#actual-180-mw-rounds)

The active writer and default fallback use pinned V3 at `f0b3bba`. The V4 implementation in this checkout is a development version. Publishing it does not promote it to the detached live service. [Strong-signal paper results](research/methods/strong-v3/README.md)

The February 6 one-book test changed two of ten quote levels on each side in seven hourly products. It earned €6,245.11 against €6,455.43 for the original V3 prices on the same curves. The trial ended after that book, and the platform accepted the February 7 native V3 book. The narrower-margin and regime-switching studies are paper experiments. [Hourly comparison](research/methods/bounded-live-results/2026-02-06.csv)

Pinned V3 is live at 60 MW per side. The €5/MWh move toward V5’s untrailed physical forecast gained €2,203.09 versus its frozen V3 book in the September 12 live trial. The August 27 midpoint and September 16 tighter daylight limits trailed their V3 shadows by €851.87 and €748.46. Each trial ended after one submission. The October 8–19 forward test put symmetric capped V5 €24,845 behind V3. The full-day tight-span trial gained €3,480 on October 9 but lost €30,927 in the preceding eight-day replay. Across 11 forward scoreboard intervals, the best fixed peer copy earned €69,538 and V3 earned €71,331. On a separate 11-interval test the 6 MW morning-buy/afternoon-sell adjustment gained €3,758 over V3 but trailed two of the three leaders. The €2.50 peer-based price adjustment earned €4,639 more than V3 on 12 later intervals but €62,736 less than Els. The price-limited morning buy gained €4,934 over V3 in its second paper test. Its single December 5 live book trailed the V3 shadow by €571.27 on 36 additional MWh. The January 6 evening physical trial earned €6,355.39 versus €6,978.65 for its V3 shadow. The writer restored V3 and its January 7 book was accepted. [Peer comparisons](research/application/top-three-public-returns.md) [Live comparisons](research/application/midnight-60mw.md#september-12-capped-price-live-result)

V3 release `f0b3bba` is the live baseline and default fallback. It resumed its normal 20 MW book after the three-book calibration trial. The candidate earned −€541.47 against −€433.52 for the original V3 limits at the same 1 MW size. [Settled live comparison](research/application/auction-challengers.md#three-live-calibration-books-against-pinned-v3)

The three bounded physical trials have settled. Their six-hour allocations (1, 1 and 5 MW) gained €542.52 versus V3 at the same size across the three books. The ordinary 20 MW pinned V3 writer resumed after each submission. Full-book physical paper gains weakened over the following days. [Trial results](research/application/forward-model-desk.md#live-trial-with-v3-as-control)

On June 30 a three-hour daytime midpoint trial earned €21,128.07 against €22,894.97 for the same-size V3 counterfactual. Pinned V3 resumed after acceptance. [Live comparison](research/application/v3-thermal-switch.md#live-check-on-june-30)

The pinned V3 writer switched automatically to 60 MW at midnight Prague time. The organizer accepted rounds 212–214 with 480 rows each: ten 6 MW buys and ten 6 MW sells per hourly product, with 23–24 seconds left. The native offsets run from €4.50 to €35/MWh. [Verified cutover](research/application/midnight-60mw.md) · [Pinned V3 release](https://github.com/Krzysztof-Ad/SFHackathon/tree/baseline/v3-live)

## Live deployment as of 20:38 UTC on 28 November

The single writer restored V3 release `f0b3bba` at its 20 MW per-product, per-side cap. V4's 1 MW trial triggered its €250 cumulative released-loss guard on simulated March 10. Its partial mark was −€490.24 when the watchdog acted, and its completed day earned −€530.62. V4 earned +€500.81 across the preceding two trial days. These releases traded at different sizes. Compare identical hourly books at 1 MW to assess model quality. The outage and blended-limit challengers are paper strategies. [Results and comparisons](research/application/auction-challengers.md)

**V4 decomposed Bayesian fair-value quoting: Ridge-anchored `P_DA` + robust pure-physical `Spread` ensemble (`Huber + Ridge + Winsorized HGB`), sized to the brief's full MW and row caps with scarcity-slope 10-rung laddering.** For each hourly product, predict day-ahead clearing price $\hat{C}$ and settlement spread $\hat{S}$ separately, then place two-sided Bayesian winner's-curse limits:

$$b_h = \hat{C}_h + \operatorname{clip}\!\left(\frac{\hat{S}_h - m}{1 - \beta_{\text{eff}}},\; -35,\; +35\right), \qquad a_h = \hat{C}_h + \operatorname{clip}\!\left(\frac{\hat{S}_h + m}{1 - \beta_{\text{eff}}},\; -35,\; +35\right)$$

with $\beta_{\text{eff}} = 0.50$ and $m = €4.0/\text{MWh}$. At 1 row/side (Phase 1–2, 20 MW cap), quotes the full side cap at $(b_h, a_h)$; at 10 rows/side (Phase 3 at 60 MW, Phase 4 at 180 MW), distributes the full side cap across 10 tranches with scarcity-regime slope shading $k_{\text{opt}} = \lambda_{\text{regime}} \left(\frac{2(1 + \beta_{\text{imp}})}{1 - \beta_{\text{eff}}} - 1\right)$. [Competition rules](task/README.md) · [Model and order construction](src/strategy.py)

## V4 development changes

1. **Fixed stale D-1 hot-path lag bug**: In V3, `sync_cold_path()` ran *after* `play()`, leaving `D-1` DA prices and `D-1` morning (`00:00–11:00 UTC`) realised fundamental errors as `NaN` at decision time. V4 fetches `get_round_data()` concurrently *inside* `play()` and folds it into `context_frame` (45-day rolling window) before `plan_orders()`.
2. **100% pure-physical spread features (zero price/spread lags)**: Removes lagged price/spread inputs from the spread model (making it immune to competitor price distortion) and adds `3d / 7d / 14d / 30d` rolling physical forecast errors (`load`, `wind`, `solar`, `thermal`, `residual_load`) plus `dm1_morn_rl_err`, exact DA auction weights (`R² = 0.99999`), intra-day ramps, and `1h−9h`/`1h−17h` forecast revisions.
3. **Robust spread losses**: `35% HuberRegressor + 30% Ridge + 35% HGB` on `[-120, +120]` Winsorized spreads eliminates extreme outlier distortion and stabilizes hit rate across regimes.
4. **Bayesian $\beta_{\text{eff}} = 0.50$ limits + scarcity-aware 10-rung laddering**: Calibrated on all 17,544 historical `day_ahead_curves` (`λ = 0.0045` on coal plateaus vs `0.013–0.0145 EUR/MWh/MW` on nuclear/coal-gas cliffs) to avoid self-impact losses at 60–180 MW.
5. **Validated performance (1 MW → ×20 at Phase-2 cap)**:
   - **2024 Full Year OOS**: **+€82,402** (+€1.65M at 20 MW), H1 +€39,422 / H2 +€42,980, **12/12 positive months**, +€45,095 stressed (-€5).
   - **Live 50 days (Jan 1 – Feb 19, 2025)**: **+€16,266** (**+€325,313 at 20 MW**), **65.7% hit rate**, **36/50 positive days**, `corr(spread) = +0.320`, `DA_MAE = €5.46/MWh` (Feb 1–19: +€39,258 at 20 MW, 13/19 positive days).

## V7 aggressive challenger & V3 Meta-Turbo switcher (branch `tomek`)

Experimental high-upside challenger in [src/strategy.py](src/strategy.py) on offline research branch `tomek` (live API/trading is hard-disabled on `tomek`; do not merge branch `tomek` directly—copy only `src/strategy.py` and restore `CACHE = Path.home() / ".cache" / "sfhackathon" / "history"` if promoted).

### What V7 does differently from pinned V3 and V4

1. **120-day exponential recency weighting (`RECENCY_HALF_LIFE_DAYS = 120`)**: Weights recent months higher in all spread models so the challenger adapts rapidly to seasonal and competitor-regime shifts rather than averaging equally over 2+ years.
2. **Dual-path spread ensemble (50% decomposed physical balancing law + 50% enhanced direct spread)**:
   - **Physical path:** Fits separate models for the four underlying forecast errors (`load_err`, `wind_err` at `80% Ridge / 20% regHGB`; `solar_err`, `th_gap` at `50/50`) using regularized HGB (`lr=0.03, max_leaf_nodes=12, min_samples_leaf=100, l2=30`) to eliminate V3/V4 HGB overfitting, then maps predicted GW errors to EUR/MWh via a learned `Ridge(alpha=10)` balancing law.
   - **Direct path:** `40% Ridge + 30% Huber + 30% regHGB` with zero-API gate-visible additions: daily outlook aggregates (`day_mean_util`, `day_max/min_util`, `day_mean_solar/wind/res`, daily provider dispersion), piecewise scarcity/curtailment kinks (`u_low_20`, `u_mid_20_30`, `u_high_40`, `u_high_48`), weather-scarcity interactions (`wind_x_util`, `solar_x_util`), and announced thermal capacity jumps (`th_jump_1d`, `th_jump_3d`).
   - **Clearing price (`DA`):** Keeps lean V4 `Ridge + HGB` without DA residual correction (residual correction improved DA MAE but hurt re-cleared live P&L against rival curves).
3. **Phase-aware selective "no-handbrake" execution (`BETA_EFF = 0.52`, `MARGIN = 4.5`, `REACH_CAP = 60`)**:
   - **180 MW self-impact guard on flat hours:** When `cap_mw > 90`, widens base slope shading (`k_scale = 1.30`) and uses back-loaded rung weights (`[0.6..1.5]`) to avoid quadratic balancing feedback bleed (`~€4.87/MWh` at 180 MW) on noisy hours.
   - **Same-Sign Pre-Gate Trend Accelerator:** Strictly PIT `pregate_sp24` (hours finished by `D−1 11:00 UTC`). When `|pregate_sp24| >= 8`, `|S_hat| >= 4`, and signs agree, cuts aligned margin to `1.4 EUR/MWh`, compresses slope (`0.60x`), boosts `beta_eff` by `+0.06`, widens opposite-side margin (`8.5 EUR/MWh`), and tapers opposite-side volume to `70%` (stops self-hedging into trends without ever shifting center against today's physical forecast).
   - **High-Conviction Turbo:** When `|S_hat| >= 14 EUR/MWh`, applies aligned margin `1.8 EUR/MWh`, slope `0.70x`, `beta_eff + 0.06`, opposite margin `7.5 EUR/MWh`, and `70%` opposite cap.
4. **Built-in Safe V3 anchor + Out-of-Fold Regime Meta-Switcher (`DEFAULT_MODE = "meta_turbo"`)**:
   - Fits a Safe V3 spread head alongside V7 and trains a regularized `LogisticRegression(C=0.15)` meta-model on strictly time-ordered internal OOF daily counterfactuals (`PnL_V7 > PnL_V3`) using gate-visible daily features (signal magnitude, V3/V7 sign agreement, utilization, pre-gate trend/volatility).
   - Outputs continuous weight `w_agg ∈ [0.50, 1.00]` blending the aggressive V7 book with the defensive V3 book (`mode` supports `"meta_turbo"`, `"aggressive"`, or `"safe_v3"`). `plan_orders()` runs in ~`74 ms` mean (`87 ms` p95) for 20s Phase 4 rounds (`fit_settlement()` ~`12 s` async in background).

### Evidence & honest caveats

- **21-month expanding walk-forward (exact curves, `FB = 0.01843 €/MWh/MW`):**
  - **2023-07..2024-12 (549d) @ 60 MW:** `meta_turbo` `+€6,567k` (`+€2,391k` vs V3; `S5 +€1,364k`, `FB2x +€2,010k`); **@ 180 MW:** `+€14,289k` (`+€4,011k` vs V3; `S5 +€1,319k`, `FB2x +€1,237k`, positive in all 4 half-years).
  - **Real live 2025-01..03-21 (80d, actual rival curves, zero 2025 training):** At exact historical `1/20 MW` phase caps, `meta_turbo` earned `+€222.5k` vs `+€101.1k` official `2Good2BeTrue` realized P&L (`+€121.4k`, 48/80 days won); re-cleared at `180 MW`: `+€5,043k` vs `+€3,437k` pinned V3 (`+€1,605k`, `t = +2.73`, `S5 +€1,199k`, `FB2x +€1,278k`).
- **Caveats & known risks:**
  - **Requires periodic refitting:** On a 446-day zero-refit blind holdout (trained only on 2023) at `180 MW`, stale 120-day recency weights kept positive `FB1x` (`+€1.35M`) but lost in `S5` (`−€692k`) and `FB2x` (`−€1.04M`) vs V3. Refit asynchronously every 7–14 simulated days in live play.
  - **Winter-to-spring seasonal transition risk:** Underperformed V3 in March 2024 (`−€724k` @ 180 MW in zero-refit) and on 4 untouched live days `2025-03-22..25` (`+€20k` vs `+€61k` official at 20 MW; `+€136k` vs `+€333k` V3 at 180 MW) as 120-day weights lagged the sudden spring solar shift.
  - **Higher tail variance:** Worst day at `180 MW` increases from `−€241k` (V3) to `−€356k..−€374k` (`V7` / `meta_turbo`).

## Running the live trader

- Preview the current book with `uv run --locked python -m sfhackathon.strategy preview`.
- Replay the historical archive with `uv run --locked python -m sfhackathon.strategy replay`.
- Single-writer service (`dev.sfhackathon.live`) runs from a detached Git release with WAL SQLite persistence (`ledger.sqlite3`), paced cold-path backfill (`0.25s` spacing to avoid `429` bursts), and asynchronous background refitting every 72 newly completed live hours. [Live loop](src/live.py) · [Order operations](task/order-operations.md)
- Read official cumulative P&L and the latest accepted round with `uv run --locked python -m sfhackathon.results`.
- Read events with `tail -f ~/.local/state/sfhackathon/live/writer.log`. Promote a reviewed commit with `python3 src/deploy_live.py COMMIT_SHA`.
