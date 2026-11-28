# First strategy for the organizer's market

Start with a **1 MW buy limit €5 below predicted hourly settlement and a 1 MW sell limit €5 above it**. In a uniform-price auction those limits let the clearing price choose the side. Both orders can rest together. At most one can fill for the hour. Use the spread model as a paper challenger. The €5 buffer and pilot size are implementation choices. [Auction rules](../../task/README.md) · [[auction-bidding-and-evaluation]]

## Which rules survived a change of period?

The verified organizer archive for the opening game contains 17,544 hourly rows, with 17,532 released settlement labels. Fit each model on all hourly outcomes released by the noon UTC gate for the first day of each evaluation half. Freeze the model for the half. The two rolling controls look back only to the same hour on earlier weeks. Forecast inputs are UTC hour, weekend, the means and provider deviations for load, wind and solar, forecast residual load and announced thermal availability. Each order is 1 MW for one hour. Model marketable limits use the opening brief's bounds of −€500 and €1,200/MWh. The replay fills strictly inside the limit at the historical uniform price, ignores ties, and settles against the actual simulated hourly outcome. Twelve unreleased hours on December 31 are excluded. [Replay and live preview](../../src/strategy.py) · [Official data definitions](../../task/data-and-timing.md)

| Policy | Jan–Jun 2024 P&L | Jul–Dec 2024 P&L | Jul–Dec filled MWh | Jul–Dec worst day |
|---|---:|---:|---:|---:|
| Empty | €0 | €0 | 0 | €0 |
| Always buy | −€26,125 | €14,786 | 4,404 | −€1,993 |
| Always sell | €26,125 | −€14,786 | 4,404 | −€3,086 |
| Training mean spread by UTC hour | €14,332 | €6,477 | 4,404 | −€1,411 |
| Same hour last week | €24,536 | −€1,803 | 4,403 | −€1,759 |
| Mean of four same-weekday hours | €14,733 | −€4,207 | 4,404 | −€1,513 |
| Boosted spread forecast, trade on signals beyond ±€5/MWh | €14,232 | €25,080 | 3,113 | −€1,667 |
| **Boosted settlement forecast, two limits ±€5/MWh** | **€13,471** | **€38,199** | **3,790** | **−€1,852** |
| Choose limits from 160 similar historical hours | −€7,117 | €15,174 | 2,556 | −€1,444 |

Selecting the winner by first-half P&L alone would have chosen always selling and lost €14,786 in the second half. The two-sided model is our choice **after comparing both halves**. Its advantage still needs a prospective live test. The weekly controls from the Czech work also changed rank across periods. The directional spread model made money in all six months of the later period, the settlement model in five. The earlier neural-network result used a different market. This simulator comparison does not test a neural network. [[czech-spread-model-comparison]]

The settlement strategy earned €3.68 and €10.08 per filled MWh across the two halves. In a stress case that moved the hypothetical entry price €5/MWh against each side, recomputed fills and held settlement fixed, it returned **−€2,981** and **+€19,335**. The historical curves and prices exclude teams. This replay assumes full interior fills at 1 MW and leaves settlement unchanged. Larger size needs an auction-curve replay and live evidence of how other teams affect settlement. [Organizer market description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md)

## From preview to trading

Run these from the repository root. The commands use the saved credential, verify the active game's private archive in the local user cache and issue only reads.

```sh
uv sync --locked
uv run --locked python -m sfhackathon.strategy replay
uv run --locked python -m sfhackathon.strategy preview
```

For a round writer, load and fit once before the trading loop. For each open round score the published products, apply the active price and volume limits, and recheck the server deadline. Persist the full order list, round ID, submission UUID and expected revision before submitting. Read back the accepted revision. Once results release, track fills, realised spread per filled MWh and official P&L against the directional challenger on the same hours. Keep volume at the pilot size until those comparisons support an increase. The preview currently refits from the historical archive each invocation. [Order operations and recovery](../../task/order-operations.md)
