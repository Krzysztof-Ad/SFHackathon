# Trading methods and historical replays

Start with [[live-simulation|the live simulation notes]] for the shared auction and automatic settlement. See [[strategy-evidence|the strategy scorecard]] for historical results. Each replay describes its own fill, price and timing assumptions.

| Question | Research notes |
|---|---|
| How did execution and exit timing affect the Czech replays? | [Trade feeds and execution](intraday-execution-and-flexibility.md) · [Czech exit windows and depth](czech-trade-windows.md) · [Independent Czech tape cohorts](czech-native-challenger.md) |
| How are limits accepted and priced? | [Auction curves and joint scenarios](auction-curves-and-joint-scenarios.md) · [Czech day-ahead limit tests](czech-limit-bid-results.md) · [Entry and exit in successive auctions](sequential-auction-bids.md) |
| If scoring uses an index, which prices enter it? | [Sensitivity to the settlement mark](czech-settlement-sensitivity.md) · [Czech bids using pre-auction trades in the settlement average](czech-partial-vwap.md) |
| Which historical price and volume baselines are worth comparing? | [Price-only models](czech-spread-model-comparison.md) · [Daily matched buys and sells](czech-adaptive-strategies.md) · [Attribution by quarter](czech-spread-attribution.md) · [Market and weather inputs](czech-market-inputs.md) · [Forecasting studies](forecasting-and-neural-networks.md) |
| Which challenger improved on V4 in the simulator? | [[auction-challengers|Planned outage extensions, model blends, scenarios and directional persistence]] |

## Historical simulator scripts

- `replay_physical_spread.py` and `replay_planned_outages.py` use the V3 strategy in [the original research revision `be5b80e`](https://github.com/Krzysztof-Ad/SFHackathon/tree/be5b80ee92b1f058cf5313873776b5daba0d6918). Run the copies in a checkout of that revision with the extracted organizer archive.
- `live-highs/readiness_dryrun.py` uses the ladder API from [release `c96eee0`](https://github.com/Krzysztof-Ad/SFHackathon/tree/c96eee0694fdcb4020a0d3da7c045e153d58dd22). With that release checked out and its environment installed, run `uv run --locked python /path/to/main/research/methods/live-highs/readiness_dryrun.py` from the release checkout.
- The V4 outage replay and paper observer accept a pinned V4 source or checkout. [V4 command lines and input paths](../application/auction-challengers.md#reproduce-the-comparisons)
