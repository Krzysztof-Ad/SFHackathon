# Current trading strategy

Repricing the innermost 6 MW ask to the third rung recovered €1,433 of March’s €17,357 positive-spread loss in Prague mornings. Profitable negative-spread shorts gave up €1,716. [Surgical morning replay](research/methods/thermal_gate/failures.md#moving-only-the-first-morning-sell-rung)

Halving every morning sell while retaining native buys cost €9,784 across the 06–11 UTC window and €32,942 across Prague 06:00–09:59 on 239 matched native 60 MW days. [Morning risk and earnings](research/methods/thermal_gate/failures.md#lower-morning-sell-exposure-at-60-mw)

A paper replay of the 60 MW native ladder shifted only its fair value using refreshed D−1 inputs. It lost €1,621 against V3 on seven later days, or €8,745 after a €5 charge per changed net MWh. [Paired replay and daily results](research/methods/thermal_gate/failures.md#refreshing-the-previous-days-inputs)

V3 release `f0b3bba` is the live baseline and default fallback. It resumed its normal 20 MW book after the three-book calibration trial. The candidate earned −€541.47 against −€433.52 for the original V3 limits at the same 1 MW size. [Settled live comparison](research/application/auction-challengers.md#three-live-calibration-books-against-pinned-v3)


The two-stage physical paper candidate earned €66,044 against €17,991 for original V3 limits on the 12 April–10 May reconstructed auctions at equal 20 MW size. The 24 April result contributed €44,007 of its €48,053 advantage. Prospective comparison began 16 May. [Model, fit and paired auction evidence](research/methods/thermal_gate/README.md)

## Live deployment as of 20:38 UTC on 28 November

The single writer restored V3 release `f0b3bba` at its 20 MW per-product, per-side cap. V4's 1 MW trial triggered its €250 cumulative released-loss guard on simulated March 10. Its partial mark was −€490.24 when the watchdog acted, and its completed day earned −€530.62. V4 earned +€500.81 across the preceding two trial days. These releases traded at different sizes. Compare identical hourly books at 1 MW to assess model quality. The outage and blended-limit challengers are paper strategies. [Results and comparisons](research/application/auction-challengers.md)

The development candidate quotes a day-ahead auction using a separate forecast for the clearing price and the settlement spread. The trading Mac runs the release selected by its launch agent. Inspect the release path below to identify the strategy submitting orders.

## How the candidate bids

1. Fit the V3 clearing-price model on gate forecasts, gas, coal, CO₂ and prior auction prices. Fit the V3 spread model on physical forecasts, revisions, and released market and fundamental errors. The clearing model adds a gradient-boosted residual to a Ridge regression. The spread model averages Ridge and gradient-boosted predictions with equal weights.
2. For each hour, use 75% of its model spread and 25% of the mean spread across the 24 hourly products that **ended by the noon UTC gate**. If any of the 24 spreads is unavailable, use the model spread alone. The live runner requests D−2 and D−1 data before planning, validates the game and cutoff, and falls back to its cached context when the optional read misses the deadline. Current-day auction outcomes never enter the quotes.
3. Let C be forecast clearing and S the blended spread. Quote a buy at **C + (S − m)/(1 − β)** and a sell at **C + (S + m)/(1 − β)**. The candidate uses β = 0.50 and starts at m = €4/MWh. A €1 auction surprise is assumed to move expected settlement by €0.50. The first limits sit €8/MWh either side of C + 2S. At the later 10-row caps, split the side volume across expected-edge margins from €4 to €35. The corresponding limit offsets are €8 to €70/MWh. The planner uses the round's per-side caps by default. The cap limits orders, and actual fills determine exposure. [Strategy](src/strategy.py) · [Auction rules](task/README.md)

## Evidence and limits

In a 1 MW replay with coefficients fitted at the opening 2024 gate, the old V3 rule earned €74,945. Changing the limits alone earned €80,560. Combining the limits with the trailing spread earned €95,656. Under €15/MWh adverse entry with fills recalculated, those figures were +€3,132, −€4,596, and +€7,029 respectively. The archive contains zero teams. The provider weights were inferred using both archive years. These are retrospective policy comparisons, and live settlement can move when teams trade. [Research and live observations](research/application/simulator-strategy.md#conditional-limits-and-released-spreads)

## Running the trader

- Replay the verified archive with `uv run --locked python -m sfhackathon.strategy replay`. Use `uv run --locked python -m sfhackathon.strategy preview` for a read-only example book. The preview fits on the archive; the writer also fits on released live rows. [Live runner](src/live.py)
- Read released P&L with `uv run --locked python -m sfhackathon.results`. Add `--round-id UUID` to distinguish partial and complete results for one book.
- Inspect the active release with `/usr/libexec/PlistBuddy -c 'Print :WorkingDirectory' ~/.local/state/sfhackathon/live/dev.sfhackathon.live.plist`. Inspect acceptances with `tail -f ~/.local/state/sfhackathon/live/writer.log`.
- Develop in the normal checkout. Explicitly promote a reviewed release with `python3 src/deploy_live.py COMMIT_SHA` on the trading Mac. An earlier SHA rolls back. The isolated release uses the same single-writer lock and journal. [Submission and recovery](task/order-operations.md)
