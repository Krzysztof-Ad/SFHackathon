# Current trading strategy

A 60 MW quarterly V3/V5 rule missed a reversal within Q1. Full untrailed V5 beat its V3 selection by €181,833 after modeled feedback on 23 later days. [Calendar study](research/methods/seasonal-v5/method.md)

The February 6 one-book test changed two of ten quote levels on each side in seven hourly products. It earned €6,245.11 against €6,455.43 for the original V3 prices on the same curves. The trial ended after that book, and the platform accepted the February 7 native V3 book. The narrower-margin and regime-switching studies are paper experiments. [Hourly comparison](research/methods/bounded-live-results/2026-02-06.csv)

Pinned V3 is live at 60 MW per side. The €5/MWh move toward V5’s untrailed physical forecast gained €2,203.09 versus its frozen V3 book in the September 12 live trial. The August 27 midpoint and September 16 tighter daylight limits trailed their V3 shadows by €851.87 and €748.46. Each trial ended after one submission. The October 8–19 forward test put symmetric capped V5 €24,845 behind V3. The full-day tight-span trial gained €3,480 on October 9 but lost €30,927 in the preceding eight-day replay. Across 11 forward scoreboard intervals, the best fixed peer copy earned €69,538 and V3 earned €71,331. On a separate 11-interval test the 6 MW morning-buy/afternoon-sell adjustment gained €3,758 over V3 but trailed two of the three leaders. The €2.50 peer-based price adjustment earned €4,639 more than V3 on 12 later intervals but €62,736 less than Els. The price-limited morning buy gained €4,934 over V3 in its second paper test. Its single December 5 live book trailed the V3 shadow by €571.27 on 36 additional MWh. The January 6 evening physical trial earned €6,355.39 versus €6,978.65 for its V3 shadow. The writer restored V3 and its January 7 book was accepted. [Peer comparisons](research/application/top-three-public-returns.md) [Live comparisons](research/application/midnight-60mw.md#september-12-capped-price-live-result)

V3 release `f0b3bba` is the live baseline and default fallback. It resumed its normal 20 MW book after the three-book calibration trial. The candidate earned −€541.47 against −€433.52 for the original V3 limits at the same 1 MW size. [Settled live comparison](research/application/auction-challengers.md#three-live-calibration-books-against-pinned-v3)

The three bounded physical trials have settled. Their six-hour allocations (1, 1 and 5 MW) gained €542.52 versus V3 at the same size across the three books. The ordinary 20 MW pinned V3 writer resumed after each submission. Full-book physical paper gains weakened over the following days. [Trial results](research/application/forward-model-desk.md#live-trial-with-v3-as-control)

On June 30 a three-hour daytime midpoint trial earned €21,128.07 against €22,894.97 for the same-size V3 counterfactual. Pinned V3 resumed after acceptance. [Live comparison](research/application/v3-thermal-switch.md#live-check-on-june-30)

The pinned V3 writer switched automatically to 60 MW at midnight Prague time. The organizer accepted rounds 212–214 with 480 rows each: ten 6 MW buys and ten 6 MW sells per hourly product, with 23–24 seconds left. The native offsets run from €4.50 to €35/MWh. [Verified cutover](research/application/midnight-60mw.md) · [Pinned V3 release](https://github.com/Krzysztof-Ad/SFHackathon/tree/baseline/v3-live)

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
