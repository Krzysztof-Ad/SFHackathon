# Current trading strategy

**V3 decomposed fair-value quoting: Ridge-anchored `P_DA` + stationary physical `Spread` ensemble, sized to the round brief's full MW and row limits (1 row at 20 MW, 10-rung elastic ladder at 60/180 MW).** For each hourly product, predict day-ahead clearing price $\hat{P}_{DA}$ and settlement spread $\hat{S} = E[P_{\text{settle}} - P_{DA}]$ separately, form fair settlement $\hat{F} = \hat{P}_{DA} + \hat{S}$, and quote two-sided limits starting at $\hat{F} \pm €4.5/\text{MWh}$. The uniform auction price selects side and filled rungs automatically. Apply exact price bounds, integer-kW volume caps and row limits from the active round brief. [Competition rules](task/README.md)

## Why V3 replaces V1/V2

- **Exact DA auction structure (`R² = 0.99999`)**: Historical `day_ahead_curves` reveal time-invariant provider weights (`DA_wind = 0.665·f1 + 0.212·f2 + 0.053·f3 + 0.070·f4`, `DA_solar = 0.368·f1 + 0.070·f2 + 0.374·f3 + 0.188·f4`, `DA_load ≈ 25% each`) while `wind_f1` has +672 MW downward bias and `load_f4` lags morning/evening ramps.
- **No fuel-drift or live-overweighting trap**: V2 predicted `P_settle` directly with a 3× live weight on Jan 1–24 (+€30/MWh spreads), causing it to buy 24/24 hours into the sudden Jan 25–28 negative flip (-€41, -€21, -€40, -€54/MWh). V3 separates:
  1. **`P_DA` model (`Ridge + HGB residual`, equal weights)**: uses exact DA-weighted forecasts, thermal margin/utilization, prompt **gas, coal, CO2** prices, clean thermal marginal-cost proxies (`gas_mc`, `coal_mc`), and D-1 DA anchors. Linear Ridge base extrapolates cleanly across fuel regimes (`DA_MAE ≈ €5.0/MWh` live).
  2. **`Spread` ensemble (`50% Ridge + 50% HGB`, equal weights, NO raw fuel levels)**: uses stationary physical imbalance drivers — DA provider weight mismatches, intra-day ramps (capturing real-time thermal ramp derating), forecast revisions (`1h − 9h` and `1h − 17h` from `/api/game/forecasts`), strictly pre-gate D-1 morning realised spreads & fundamental errors (`D-1 00:00–11:00 UTC` from `/api/game/data`) plus rolling 3d/7d lags, and diurnal/seasonal cycles.
- **Evidence across regimes (1 MW normalized → ×20 at Phase-2 cap)**:
  - Live Jan 1–24 (positive regime): **+€5,608** (+€112k at 20 MW), 61.0% hit rate.
  - Live Jan 25–28 (negative crash where V2 lost -€30k): **+€503 profit** (+€10k at 20 MW), 60.0% hit rate, net short.
  - 2024 full year OOS (trained strictly on 2023): **+€55k–€70k/yr** with positive stressed P&L across all four quarters.
  - Live curve self-impact at 20 MW is only €0.10/MWh mean (median €0.00); 60/180 MW phases use a 10-rung ladder from `±€4.5` to `±€35/MWh`. [Model and order construction](src/strategy.py)

## Running the live trader

- Preview the current book with `uv run --locked python -m sfhackathon.strategy preview`.
- Replay the historical archive with `uv run --locked python -m sfhackathon.strategy replay`.
- The trading Mac runs one writer from a detached Git release with its own locked Python environment (`dev.sfhackathon.live`). Between rounds, it syncs `/api/game/data` (market + realised fundamentals) and `/api/game/commodity-curves` into WAL SQLite (`ledger.sqlite3`) and refits asynchronously off the hot path; on the hot path it fetches `brief`, `orders`, and `forecasts` concurrently with deadline-aware retries. [Live loop](src/live.py) · [Order operations](task/order-operations.md)
- Read official cumulative P&L and the latest accepted round with `uv run --locked python -m sfhackathon.results`. Add `--round-id UUID` for an earlier round.
- Read events with `tail -f ~/.local/state/sfhackathon/live/writer.log`. Promote a reviewed commit with `python3 src/deploy_live.py COMMIT_SHA`.
