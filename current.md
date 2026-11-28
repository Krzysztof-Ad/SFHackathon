# Current trading strategy

The development candidate quotes a day-ahead auction using a separate forecast for the clearing price and the settlement spread. The trading Mac runs the release selected by its launch agent. Inspect the release path below to identify the strategy submitting orders.

## How the candidate bids

1. Fit the V3 clearing-price model on gate forecasts, gas, coal, CO₂ and prior auction prices. Fit the V3 spread model on physical forecasts, revisions, and released market and fundamental errors. The clearing model adds a gradient-boosted residual to a Ridge regression. The spread model averages Ridge and gradient-boosted predictions with equal weights.
2. For each hour, use 75% of its model spread and 25% of the mean spread across the 24 hourly products that **ended by the noon UTC gate**. If any of the 24 spreads is unavailable, use the model spread alone. The live runner requests D−2 and D−1 data before planning, validates the game and cutoff, and falls back to its cached context when the optional read misses the deadline. Current-day auction outcomes never enter the quotes.
3. Let C be forecast clearing and S the blended spread. Quote a buy at **C + (S − m)/(1 − β)** and a sell at **C + (S + m)/(1 − β)**. The candidate uses β = 0.50 and starts at m = €4/MWh. A €1 auction surprise is assumed to move expected settlement by €0.50. The first limits sit €8/MWh either side of C + 2S. At the later 10-row caps, split the side volume across expected-edge margins from €4 to €35. The corresponding limit offsets are €8 to €70/MWh. The planner uses the round's per-side caps by default. The cap limits orders, and actual fills determine exposure. [Strategy](src/strategy.py) · [Auction rules](task/README.md)

## Evidence and limits

In a 1 MW replay with coefficients fitted at the opening 2024 gate, the old V3 rule earned €74,945. Changing the limits alone earned €80,560. Combining the limits with the trailing spread earned €95,656. Under €15/MWh adverse entry with fills recalculated, those figures were +€3,132, −€4,596, and +€7,029 respectively. The archive contains zero teams. The provider weights were inferred using both archive years. These are retrospective policy comparisons, and live settlement can move when teams trade. [Research and live observations](research/application/simulator-strategy.md#conditional-limits-and-released-spreads)

An offline spread-persistence challenger combines D−2 to D−8 same-hour spreads with the 24 spreads ending by the gate, including D−1 morning. It fits nonnegative weights on archive data and selects a side only above €5/MWh predicted edge. In 2024 the marketable variant earned €43,375 versus €95,656 for V3 conditional. Across complete live days through March 10 it earned €19,879 versus €21,378, and €4,219 versus €3,386 under €15/MWh stress. The previous-day and V3 clearing anchors both reduced gross EUR relative to marketable orders. The replay assumes fixed market prices apart from the stated execution stress. [Challenger](src/strategy_regime.py) · [Offline replay](research/methods/replay_regime_spread.py)

## Running the trader

- Replay the verified archive with `uv run --locked python -m sfhackathon.strategy replay`. Use `uv run --locked python -m sfhackathon.strategy preview` for a read-only example book. The preview fits on the archive; the writer also fits on released live rows. [Live runner](src/live.py)
- Read released P&L with `uv run --locked python -m sfhackathon.results`. Add `--round-id UUID` to distinguish partial and complete results for one book.
- Inspect the active release with `/usr/libexec/PlistBuddy -c 'Print :WorkingDirectory' ~/.local/state/sfhackathon/live/dev.sfhackathon.live.plist`. Inspect acceptances with `tail -f ~/.local/state/sfhackathon/live/writer.log`.
- Develop in the normal checkout. Explicitly promote a reviewed release with `python3 src/deploy_live.py COMMIT_SHA` on the trading Mac. An earlier SHA rolls back. The isolated release uses the same single-writer lock and journal. [Submission and recovery](task/order-operations.md)
