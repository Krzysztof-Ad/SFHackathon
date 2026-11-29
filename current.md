# Current trading strategy

**Live since 02:42 UTC on 29 November:** release `194d353` (branch `live/v3-highs`) runs pinned V3 with a ladder profile read from `~/.local/state/sfhackathon/live/ladder.json` at every round. The profile keeps the V3 center model and changes execution: span 14 at 60 MW and 18 at 180 MW instead of 30.5, sell MW moved to the outer rungs for 10–15 UTC, and the center shifted by k × clip(Ŝ), where Ŝ blends an hourly and a day-level forecast of settlement minus clearing from gate forecasts (k = 1, clip €20 at both caps), plus a 7.5% pull of each hour's center toward the day's mean fair and a €5 lean of the day's centers per unit of yesterday's own net position over the cap (read from the round-data feed while bidding). On 349 days of exact re-clearing the tilt and ladder earned €1.38m more than native at 60 MW (paired daily t = 4.3) and €2.85m more on the 180 MW proxy (t = 3.2, €1.85m at twice the settlement feedback). December–February is slightly negative. No 180 MW rival book has been observed. Delete the profile file to post the native V3 book from the next round, or run `python3 src/deploy_live.py f0b3bba` to return to the pinned release. [Evidence, caveats and commands](research/application/v3-tight-ladder-and-tilt.md)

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

## Running the live trader

- Preview the current book with `uv run --locked python -m sfhackathon.strategy preview`.
- Replay the historical archive with `uv run --locked python -m sfhackathon.strategy replay`.
- Single-writer service (`dev.sfhackathon.live`) runs from a detached Git release with WAL SQLite persistence (`ledger.sqlite3`), paced cold-path backfill (`0.25s` spacing to avoid `429` bursts), and asynchronous background refitting every 72 newly completed live hours. [Live loop](src/live.py) · [Order operations](task/order-operations.md)
- Read official cumulative P&L and the latest accepted round with `uv run --locked python -m sfhackathon.results`.
- Read events with `tail -f ~/.local/state/sfhackathon/live/writer.log`. Promote a reviewed commit with `python3 src/deploy_live.py COMMIT_SHA`.
