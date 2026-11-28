# The Day-Ahead Game

**The team with the highest total P&L in EUR wins.** In each round, bid on the 24 hourly electricity products for the next simulated delivery day. The auction establishes the entry price. The game then settles every filled position automatically. A team may buy, sell or submit an empty book. There is no requirement to match daily purchases and sales. [Official game description](sf-hackathon-competition-0.4.9/02_game-description.md) · [Competition rules](sf-hackathon-competition-0.4.9/03_competition-start.md)

## What earns a euro

For each hour, take **filled MWh × (realised hourly price − day-ahead clearing price)**, with buys positive and sells negative. One MW filled for one hour is one MWh. The realised hourly price is the arithmetic mean of the four quarter-hour settlement prices. For example, submit a 10 MW buy limited to €80/MWh. If 6 MW clears at €76 and the realised hourly price is €81, the fill earns **6 × (81 − 76) = €30**. A 6 MW sale at the same prices loses €30. Unfilled volume creates no position. [Price and volume definitions](sf-hackathon-competition-0.4.9/05_data-reference.md#prices-and-volumes)

- Consumers, generators and teams share a uniform-price auction. A buy limit sets the most the team will pay and a sell limit sets the least it will accept. All cleared orders for a product receive its clearing price. An order can fill fully, partly or zero. Large bids can move the clearing price.
- Wind and solar typically offer around zero, sometimes below it. Nuclear tends to offer slightly above zero. Other thermal generation depends more on commodity prices. Most demand is inflexible and bids at the maximum price. Flexible demand can bid lower.
- Team orders have no physical delivery behind them. They can affect the cost of balancing the system and hence settlement. The organizer withholds the exact mechanism. Historical data describe a market with zero teams. The current round's cleared curves become available after settlement. The kit documents no live pre-bid transaction tape. [Market design](sf-hackathon-competition-0.4.9/02_game-description.md#the-market) · [Curve construction and release](sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

## Competition clock and caps

CET below is Prague local time. Each round represents one delivery day, including the opening round. The uninterrupted schedule contains 1,411 rounds. Pauses still count toward elapsed competition time. Each round takes its limits at its start. [Official schedule and rules](sf-hackathon-competition-0.4.9/03_competition-start.md#schedule-and-rules)

| Prague time, 28–29 November 2026 | Real time per round | Submitted MW per hourly product **per side** | Order rows per hourly product **per side** | Accepted books per team per round |
|---|---:|---:|---:|---:|
| Sat 20:00–20:30 | 30 min | 20 | 1 | 300 |
| Sat 20:30–Sun 00:00 | 60 s | 20 | 1 | 60 |
| Sun 00:00–04:00 | 30 s | 60 | 10 | 60 |
| Sun 04:00–08:00 | 20 s | 180 | 10 | 60 |

The kit and the separately downloadable historical dataset are available from round 1. The **simulated gate** is 12:00 UTC on the day before delivery and determines which information a trader could know. The **real submission deadline** comes from game status. Subtract `server_time` from `submission_deadline` in the same response. Brief preparation uses part of the round. The server must accept the book before the deadline. Follow organizer updates in Discord `#announcements` and read the active round's brief for its actual products and constraints. [Timing rules](sf-hackathon-competition-0.4.9/03_competition-start.md#competition-timing)

## Team objectives

1. **Forecast the settlement spread.** Use only inputs available at that simulated gate. Compare a simple same-hour spread estimate with one that uses wind, solar, inflexible load, announced outages and fuel prices. Judge improvements on later delivery days by simulated EUR earned.
2. **Choose a side, limit and MW for each hour.** A positive expected spread favors a buy and a negative one favors a sale, conditional on the order clearing. Include the possibility that filling at a particular price changes the expected settlement spread. Use historical auction curves to estimate how order size affects clearing. Treat zero-team settlement as a baseline whose accuracy can change in live play.
3. **Reconcile each accepted book with its outcome.** Keep the round ID and receipt. Compare submitted MW, filled energy, clearing price, settlement and released P&L. Use the official cumulative score for ranking. Public standings freeze near the end while the team can still see its own released results. [Scores and standings](sf-hackathon-competition-0.4.9/04_client-guide.md#read-scores-and-standings) · [Live leaderboard](https://hackathon.ana.secfo.dev/)

## Desk references

- [Order operations](order-operations.md) covers credentials, price and size validation, shared rate limits, replacement, withdrawals, retries and recovery. The first-session exercise and toy bot both submit real competition orders.
- [Data and timing](data-and-timing.md) covers historical files, live feeds, release cutoffs, missing values, units and outcome fields.
- [Original v0.4.9 ZIP](sf-hackathon-competition-0.4.9.zip) · [Unmodified extracted kit](sf-hackathon-competition-0.4.9/) · [Organizer setup instructions](sf-hackathon-competition-0.4.9/01_README.md)
