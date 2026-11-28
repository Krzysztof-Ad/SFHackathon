# Second Foundation hackathon research

**Prague, 28–29 November 2026.** Second Foundation says teams of four will bid in a live auction and have their strategies evaluated against an intraday market. The public material leaves the interface, acceptance rule and exact intraday benchmark open. The closest financial analogue is a relative-value trade between the auction payment and the later value of the same delivery contract. The first thing to establish at the briefing is how one accepted bid earns or loses points. [Organizer announcement](https://www.linkedin.com/posts/secondfoundation_sf-quant-hackathon-2026-prague-november-activity-7509225518378946560-79xI)

**For a decision backed by held-out tests, start with [the strategy scorecard](application/strategy-evidence.md).** It covers the frozen signals, independent dates, strong comparators, transaction costs and the difference between an index score and a position that has to be closed.

## Start here

| Question | Read |
|---|---|
| What is confirmed, and what do we still need from the organizers? | [2026 event brief](hackathon/sf-quant-hackathon-2026.md) |
| What business problem is the company actually solving? | [Second Foundation's trading and asset businesses](company/second-foundation.md) |
| How does an electricity position change between auction and delivery? | [A Czech trading day](energy/czech-trading-day.md) |
| Which parts of classical trading apply to the contest? | [Ten financial trading ideas mapped to electricity](application/finance-to-power.md) |
| What should the team do with the first dataset and rulebook? | [From the briefing to an auction bid](application/auction-bidding-and-evaluation.md) |
| Which contracts, data feeds and news releases should we watch first? | [Czech and neighboring markets, instrument codes and release times](energy/market-watchlist.md) |

## Which method should we use?

| If the task gives us… | First method and the evidence for it |
|---|---|
| A choice of side, historical prices and automatic marking at an intraday index | Start with the same-quarter mean, median and weekly spread. Test a smaller portfolio of matched buys and sells in the quarters with the largest forecast spreads when fills are costly. Recompute payoffs at the exact settlement benchmark before choosing a strategy. [16 directional and portfolio policies](methods/czech-adaptive-strategies.md) · [Four intraday marks](methods/czech-settlement-sensitivity.md) |
| A limit bid whose price affects acceptance | Estimate clearing price and later mark together. Score each legal limit across all scenarios, counting rejected orders as zero and applying the payment rule to accepted volume. Check how often each order fills and what the filled positions earn. [Three tested limit policies](methods/czech-limit-bid-results.md) · [Auction curves and joint scenarios](methods/auction-curves-and-joint-scenarios.md) |
| A pure next-day price-forecast score and archived weather/load forecasts | Compare a seasonal or regularized model with boosted trees and one covariate-aware neural model on the same issue dates. Different models lead different markets and input sets. [Academic comparisons and six-zone live benchmark](methods/forecasting-and-neural-networks.md) |
| A required exit in a continuous order book | Compare buying now with time-sliced execution. Charge available depth and the cost of an unfilled obligation. A Czech example shows how quickly the volume available for a particular contract can thin out. [Trade tape, order flow and execution studies](methods/intraday-execution-and-flexibility.md) |
| A battery with power, energy and efficiency limits | For a single day-ahead decision, use a storage schedule optimized on the four-week quarter-hour price profile as a benchmark. For repeated trading, reoptimize against available depth and existing commitments. [Czech dispatch results](methods/czech-battery-dispatch.md) · [Continuous storage research](methods/intraday-execution-and-flexibility.md#what-does-the-battery-add) |

## What the Czech data show

The expanded replay covers **30,816 delivery quarters on 321 days**. Median, mean and weekly profiles each led a different window. Selecting up to 12 buys and 12 sales per day cut turnover substantially relative to trading every eligible mean forecast. At the same January–July volume (4,850 MWh), its maximum daily-close drawdown was €280 against €2,105 for unrestricted sides. A separate comparison of settlement marks found that identical orders could gain against the continuous mark and lose against the first intraday auction. [Adaptive strategy results and chart](methods/czech-adaptive-strategies.md) · [Settlement comparison](methods/czech-settlement-sensitivity.md)

An additional three-way comparison tested yesterday’s German–Czech price difference, Czech auction quantities and an archived Prague weather forecast. The price difference and quantities weakened the matched regression in every window. The weather forecast improved the later two windows and reduced January–July net by €14,684. [Market data, ablations and reproduction commands](methods/czech-market-inputs.md)

Across **8,544 delivery quarters on 89 days in August–October 2026**, the four-week slot mean had the smallest spread forecast error and the highest simulated net result among the models in the original price-only comparison. At €2/MWh in combined costs it made €43,576 on 7,227 MWh, ahead of ridge (€38,866), boosted trees (€35,791) and a small neural network (€29,907). At €10/MWh, every active policy in that original comparison lost money on the same trades. The comparison assumes 1 MWh per active quarter, full auction acceptance and automatic settlement at OTE’s intraday weighted average. [Method, results and limitations](methods/czech-spread-model-comparison.md)

The same models changed rank on **2–25 November (2,304 quarters)**. The buyer’s median spread flipped from +€1.66 to −€9.88/MWh. The four-week mean lost €1,262 at the lower cost, while the previous-week rule earned €17,437. The weekly rule had the largest average forecast error yet earned the most. In a separate 19-day November replay with a different threshold and date window, always selling led. Even a single quarter can change sign when the intraday benchmark changes. [November comparison](application/spread-baseline-replay.md) · [One-quarter settlement example](application/czech-spread-example.md)

## Browse by subject

| Folder | Notes |
|---|---|
| Strategy experiments | [Methods by contract, market and settlement rule](methods/methods-index.md) · [Held-out evidence](application/strategy-evidence.md) |
| Company | [Company index](company/company-index.md) · [Ownership, finances and markets](company/second-foundation.md) · [Trading technology and teams](company/trading-technology-and-teams.md) · [Operating assets and announced projects](company/business-projects.md) |
| Events | [Event index](hackathon/hackathon-index.md) · [2026 Quant Hackathon](hackathon/sf-quant-hackathon-2026.md) · [2025 Energy Hack missions and runner-up code](hackathon/energy-hack-2025.md) · [Qminers' independent trading competition](hackathon/algo-trade-arena-2026.md) |
| Energy trading | [Market timetable and cross-border gates](energy/czech-trading-day.md) · [Price formation, futures and PPAs](energy/price-drivers-and-spreads.md) · [Imbalance, reserves and batteries](energy/imbalance-and-flexibility.md) · [Gas and emissions markets](energy/gas-carbon-and-power.md) · [Public data and publication times](energy/public-power-data.md) |
| Financial trading | [Strategies, original studies and failure modes](finance/classical-trading-strategies.md) · [Auction clearing, allocation and bidding incentives](finance/call-auctions.md) |
| Application | [Finance-to-power comparison](application/finance-to-power.md) · [Auction bids and evaluation](application/auction-bidding-and-evaluation.md) · [Worked Czech settlement example](application/czech-spread-example.md) · [Baseline replay](application/spread-baseline-replay.md) |

The geographic focus is Czechia and the coupled European electricity markets. German studies supply evidence about comparable trading decisions. US exchange examples illustrate different contract designs. The participant materials will determine which market, if any, the competition reproduces.
