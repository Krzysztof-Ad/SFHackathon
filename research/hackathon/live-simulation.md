# Live simulation floor notes

The organizer’s competition kit v0.4.9, released 28 November 2026, governs the live game. Start with the [task guide](../../task/README.md). The [[sf-quant-hackathon-2026|event brief]] records the earlier public announcement.

## Auction and settlement

- Each round is one simulated delivery day with 24 hourly UTC products. Teams submit buy and sell limit orders to a shared day-ahead auction. The last accepted book goes to the auction. Orders can fill fully, in part or remain unfilled. Every cleared participant receives the product’s clearing price. Team orders can affect both the clearing and realised prices. [Game description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md) · [Submit or replace orders](../../task/sf-hackathon-competition-0.4.9/03_competition-start.md#submit-or-replace-orders)
- Filled energy settles automatically at the realised hourly price, the average of four quarter-hour prices. The score sums signed filled MWh × (realised price − clearing price) in EUR. A one-hour buy filled for 2 MW at €40/MWh earns **€12** if it settles at €46/MWh. The corresponding sell loses **€12**. The exact settlement mechanics beyond the documented price and P&L calculation are undisclosed. [Game description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md) · [Prices and volumes](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#prices-and-volumes)
- Use current-round forecasts, outage notices, fuel and carbon quotes, and released past rounds for bid decisions. A delivery day’s live auction curves become available once its round settles. Historical outcomes and curves are from the zero-team market. [Data reference](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md)

## Round timing

The opening round runs from **20:00 to 20:30 CET** on 28 November. Later rounds start at **60 seconds**, shorten to **30 seconds** four hours after the start, then to **20 seconds** eight hours after the start. The scheduled end is **08:00 CET** on 29 November. Use each round’s brief for its limits and compute time remaining from `submission_deadline` and `server_time` in the same status response. Check `#announcements` for organizer updates. [Competition instructions](../../task/sf-hackathon-competition-0.4.9/03_competition-start.md)
