# Participant orders, fills and settlement feedback

The incumbent submitted both sides in all 1,776 released game hours from January 1 through March 15, 2025. February accounted for 98.5% of the period's net €73,067 P&L. In the 240 hours with released live curves, removing the incumbent's entire submitted book changed the recorded auction price by more than rounding in 33 hours. The available releases do not identify the corresponding change in settlement price.

## Accepted volumes and realised P&L

The team's released order results and matched market outcomes cover 74 nonvoid days. One order per side occupied the organizer v0.4.9 opening/60-second phase row limit for every hour. The documented phase volume cap was 20 MW per product **per side**. [Order rules and limits](../../task/order-operations.md) · [Phase timetable](../../task/README.md#competition-clock-and-caps)

| Delivery month | Hours | Hour-sides at 20 MW | Submitted MWh | Filled MWh | Buy P&L | Sell P&L | Net P&L |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| January | 744 | 240/1,488 (16.1%) | 6,048 | 2,670 | −€25,669 | +€25,504 | −€165 |
| February | 672 | 1,008/1,344 (75.0%) | 20,496 | 8,233 | +€23,609 | +€48,367 | +€71,975 |
| March 1–15 | 360 | 576/720 (80.0%) | 11,664 | 4,922 | +€5,287 | −€4,031 | +€1,256 |

- Own limits ranged from −€26.64 to €259.21/MWh on buys and −€17.64 to €269.21/MWh on sells. Of 3,552 orders, 1,561 had positive fills and five filled partially. Submitted and filled energy numerically equal summed MW because products are one hour.
- The three best February delivery days contributed €53,086, 73.8% of the month's net P&L. The 00:00–05:59 and 18:00–23:59 UTC blocks contributed €63,876 combined, 88.7% of February's net P&L on 50.5% of its filled energy.
- In March, sells supplied 4,359 of 4,922 filled MWh (88.6%) and lost €4,031. A €34,346 loss on the worst delivery day and a €25,266 gain on the best day both exceeded the whole period's March net. The monthly volume mix varies, so monthly P&L combines exposure changes with changes in observed spreads.

## Spread conditional on a fill

Spread is signed for the submitted side. Each order counts once in the following descriptive comparison. Unfilled orders have a realised market spread but contribute zero P&L.

| Month | Side | Orders with any fill | Mean signed spread when filled | Mean signed spread when unfilled |
| --- | --- | ---: | ---: | ---: |
| January | Buy | 639/744 | +€23.29/MWh | −€17.60/MWh |
| January | Sell | 56/744 | +€24.48/MWh | −€20.94/MWh |
| February | Buy | 233/672 | +€12.72/MWh | −€6.75/MWh |
| February | Sell | 328/672 | +€7.36/MWh | −€7.02/MWh |
| March 1–15 | Buy | 50/360 | +€22.21/MWh | +€4.63/MWh |
| March 1–15 | Sell | 255/360 | −€4.22/MWh | −€13.99/MWh |

Limits select through the clearing price, which also appears in the spread. Sizes vary: January buys had positive mean signed spreads among filled rows but lost €25,669 after weighting by filled energy (−€13.43/filled MWh). March sells had a negative filled mean despite a higher conditional than unconditional spread. These statistics describe selection by the incumbent's observed limits and outcomes. The causal spread or fill response to changing a limit requires a separate counterfactual.

## What the curves reveal

The March 6–15 live auction snapshots contain all 240 hourly aggregate supply and demand curves. Their endpoint medians were 38,030 MW supplied and 24,469 MW demanded. Median largest individual price steps were 1,169 MW supply and 19,699 MW demand. These are aggregate physical and participant orders at published prices, consistent with the organizer's description of a large inflexible demand bid. Own share of the gross side medians was 0.050% supply and 0.072% demand, calculated as a median of hourly shares. The curves give aggregate MW and prices. They do not label competitors or separate their orders from physical market orders. [Market description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market) · [Day-ahead curves](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

Every own limit appeared in the published curve at four-decimal price precision. The replay found the first breakpoint where supply including the offers at that price reached demand strictly above it. That convention also handles a crossing on a buyer's price step. It reproduced all 240 published clears within €0.000051/MWh. For each hour, the replay subtracted the full submitted volume, including unfilled orders, from cumulative demand or supply at its limit and removed own-only breakpoints. This holds all other submitted orders and auction mechanics fixed. The mean absolute change was €0.071/MWh, p95 €0.601/MWh and maximum €1.350/MWh. In 31 hours the incumbent reduced the price and in two it increased it, above the rounding threshold. These are price changes at this incumbent's actual book sizes and limits. Larger orders and other limit locations may reach different steps. Published quantities are rounded to 1 kW, so the replay remains subject to precision at ties. [Curve price rule and precision](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

## What settlement feedback remains unidentified

The rules say team orders are not physically delivered and can affect balancing, with settlement mechanics undisclosed. Removing orders shifts clearing and can change other orders' fills and physical schedules. The market release shows the settlement price that occurred under the accepted books. It does not provide the same hour under alternative team positions, all teams' cleared positions by identity, or the balancing function needed to compute that alternative. Mechanical price replay can estimate what the auction would have charged with an alternative book while holding other bids fixed. Scoring those hypothetical fills against actual settlement additionally assumes that settlement holds fixed. A regression of actual settlement on own fills combines market conditions, limit selection and competitors' activity. The zero-team history is differently dated with unmatched conditions and cannot provide a causal settlement comparison. [Settlement mechanism](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market) · [Release and baseline rules](../../task/data-and-timing.md)

[Reproduction script](participants.py) reads the local ledger with SQLite `mode=ro` and the local organizer curve snapshots. The released outcome cutoff is March 15 inclusive. There are no network calls.
