# Auction fills and price impact

The organizer’s raw curves reproduce the published hourly clearing price and volume in all 11,376 hours from 1 January 2023 through 18 April 2024 UTC. With one aggressive order and fixed zero-team settlement, mean adverse clearing impact is about €0.18/MWh at 20 MW, €0.53/MWh at 60 MW and €1.58/MWh at 180 MW. At 180 MW the 99th percentile is about €18/MWh. The sample contains zero team orders, so the results measure unilateral auction impact. [Organizer data reference](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves) · [Replay](replay_auction.py)

## Clearing and marginal allocation

At an ascending price row, cumulative supply includes sellers at that price and cumulative demand includes buyers at that price. Take the first row where that supply reaches demand strictly above the row price. On the upper side of the row, demand equals the next row’s demand. This captures a crossing on a seller’s step and a crossing as price passes a buyer’s step. Cleared volume is the smaller of supply and inclusive demand at the selected row.

The replay inserts an active team limit into the price grid and holds historical quantities constant between their original steps. Better-priced orders take priority, and same-limit historical MW take priority over team MW as a conservative tie assumption. Verify allocation against released team results when available. The kit specifies clearing and volume. The allocation at a tie is a replay assumption. [Replay engine](../../src/fresh_market_auction.py) · [Organizer data reference](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

For example, consider 100 MW of supply at €10 and 150 MW at €20, with 105 MW still bid above €10. With a new 20 MW sale at €15, cumulative supply becomes 120 MW and clearing moves to €15. The sale fills 5 MW after 100 MW of better-priced historical offers.

The clearing volume is roughly 20,000 MW. A buyer step sets the zero-team clearing price in 1,083 hours (9.5%). A 180 MW order moves the price in more than 99% of those hours, compared with about 86% of seller-step hours. Locally available volume at the order limit matters more than aggregate clearing volume.

## Impact by size and clearing regime

The table reports mean adverse impact in €/MWh as **buy / sell**. Each observation adds one fully aggressive order to a historical zero-team book. The limits remove the price constraint in simulation. Live orders must comply with the round brief. [Competition rules](../../task/sf-hackathon-competition-0.4.9/03_competition-start.md#schedule-and-rules)

| Zero-team clearing regime | Hours | 20 MW | 60 MW | 180 MW |
| --- | ---: | ---: | ---: | ---: |
| All hours | 11,376 | 0.18 / 0.17 | 0.52 / 0.53 | 1.59 / 1.56 |
| Buyer step | 1,083 | 1.08 / 1.02 | 2.52 / 2.67 | 6.20 / 6.49 |
| Seller step | 10,293 | 0.08 / 0.09 | 0.31 / 0.31 | 1.11 / 1.04 |
| €0–<50 | 455 | 0.40 / 0.37 | 1.18 / 1.03 | 3.72 / 2.52 |
| €50–<100 | 4,144 | 0.12 / 0.11 | 0.39 / 0.33 | 1.26 / 1.00 |
| €100–<150 | 4,044 | 0.22 / 0.23 | 0.63 / 0.72 | 1.83 / 2.08 |
| €150 and up | 2,733 | 0.15 / 0.15 | 0.45 / 0.49 | 1.38 / 1.49 |

Across all hours, aggressive price impact reaches the 90th percentile at €0.50/0.53, €1.40/1.39 and €3.05/2.96 for 20, 60 and 180 MW, respectively. The corresponding 99th percentiles are €3.00/2.90, €7.40/7.73 and €18.30/18.00. For buyer-step hours at 180 MW, mean impact costs are €1,115/1,169 per order and the 90th percentile of price impact is €15.73/16.85 per MWh. Buyer-step labels and clearing price bands use information released after settlement. They describe replay outcomes and can be targets for a separate gate-available classifier.

## Limits and realized fill

The table shows mean fill as a percentage of submitted MW, **buy / sell**. A cushion of €x places a buy x above, or a sell x below, actual zero-team DA clearing. This future clearing reference isolates execution in replay. A live quote needs a gate-available price forecast, whose error would compound the fill and price tradeoff.

| Cushion | 20 MW fill % | 60 MW fill % | 180 MW fill % |
| --- | ---: | ---: | ---: |
| €0 | 84.53 / 4.72 | 72.93 / 2.38 | 44.75 / 0.94 |
| €1 | 97.30 / 97.42 | 92.58 / 92.51 | 80.36 / 80.21 |
| €3 | 99.56 / 99.61 | 98.29 / 98.35 | 94.89 / 95.06 |
| €10 | 99.99 / 100.00 | 99.88 / 99.91 | 98.65 / 98.68 |
| Aggressive | 100 / 100 | 100 / 100 | 100 / 100 |

At the actual clearing price, 90.5% of sell orders had no fill and 9.5% of buy orders had no fill. The asymmetry follows which historical side was marginal and the historical-first assumption at the tied price. At 180 MW and a €1 cushion, about 37% of either side’s orders filled partially. At €3 that dropped to about 10%. Mean clearing impact paid on filled MW at 180 MW was €71 per order at €1, €149–150 at €3 and €281–286 with fully aggressive limits. These costs hold historical settlement fixed and capture the loss against execution at unperturbed DA.

The 180 MW choice exposes much more tail risk, especially when a buyer step moves. A limit that preserves the forecast settlement edge caps the price paid while allowing the auction to trim MW at the margin. To estimate strategy P&L, simulate fills from limits built from gate inputs and account separately for other teams and settlement feedback. Historical auctions contain no teams and the organizer withholds the settlement-feedback mechanism. [Market design](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market)

Run from the repository root with `.venv/bin/python -m research.fresh_market_20261128.replay_auction`.
