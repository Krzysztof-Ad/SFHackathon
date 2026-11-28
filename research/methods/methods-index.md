# Trading methods and historical replays

Start with [[live-simulation|the live simulation notes]] for the shared auction and automatic settlement. See [[strategy-evidence|the strategy scorecard]] for historical results. Each replay describes its own fill, price and timing assumptions.

| Question | Research notes |
|---|---|
| How did execution and exit timing affect the Czech replays? | [Trade feeds and execution](intraday-execution-and-flexibility.md) · [Czech exit windows and depth](czech-trade-windows.md) · [Independent Czech tape cohorts](czech-native-challenger.md) |
| How are limits accepted and priced? | [Auction curves and joint scenarios](auction-curves-and-joint-scenarios.md) · [Czech day-ahead limit tests](czech-limit-bid-results.md) · [Entry and exit in successive auctions](sequential-auction-bids.md) |
| If scoring uses an index, which prices enter it? | [Sensitivity to the settlement mark](czech-settlement-sensitivity.md) · [Czech bids using pre-auction trades in the settlement average](czech-partial-vwap.md) |
| Which historical price and volume baselines are worth comparing? | [Price-only models](czech-spread-model-comparison.md) · [Daily matched buys and sells](czech-adaptive-strategies.md) · [Attribution by quarter](czech-spread-attribution.md) · [Market and weather inputs](czech-market-inputs.md) · [Forecasting studies](forecasting-and-neural-networks.md) |
| When should V3 and thermal-physical limits be combined or switched? | [Prospective midpoint and gate-level switch](physical_midpoint/README.md) |
| Which challenger improved on V4 in the simulator? | [[auction-challengers|Planned outage extensions, model blends, scenarios and directional persistence]] |
