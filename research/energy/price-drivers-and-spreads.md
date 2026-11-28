# Which electricity prices can diverge, and what can a trader hedge?

## From weather to the marginal offer

Start with forecast demand less forecast wind and solar production for the same zone and interval, all in MW. That residual must be met by other generation, storage discharge, net imports or flexible demand. More load or a thermal outage can push the clearing point up the supply curve. Wind in Germany can also affect Czech prices when cross-border capacity is available. Sunshine changes both midday supply and the evening ramp. Forecast these relationships separately by hour, season, plant availability and network state. [EPEX SPOT on marginal pricing](https://www.epexspot.com/sites/default/files/download_center_files/20220502_Policy%20note_Safeguarding%20the%20benefits%20of%20European%20power%20market.pdf) · [ENTSO-E Core coupling](https://www.entsoe.eu/bites/ccr-core/day-ahead/)

Suppose generators offer three divisible blocks of supply, 50 MW at €0/MWh, 30 MW at €45 and 20 MW at €100. Demand of 75 MW clears at €45. Losing 10 MW of the cheapest supply moves the marginal offer to €100. All accepted sellers receive the clearing price in this simplified auction. Actual SDAC deals with block orders and network constraints. A plant facing restart costs may accept a negative price to keep running. A negative price means an accepted buyer receives money for taking that energy before fees and other charges. [OTE auction algorithm, appendix 3](https://www.ote-cr.cz/en/registration-and-agreements/electricity-agreements/business-terms) · [EPEX SPOT on negative prices](https://www.epexspot.com/sites/default/files/download_center_files/202009_Market%20integration%20of%20renewables.pdf)

## Reading a move across successive markets

| What changed? | Observable implication | How to distinguish competing explanations |
|---|---|---|
| The usual midday solar peak and evening ramp | The evening auction can already be expensive when the later intraday price settles below it. On the Czech holdout, 18:00–23:45 had the highest average auction price and a negative mean buyer’s spread. | Compare the same slot across earlier days. Test whether a fresh solar or demand forecast improves on the historical slot average. The price-level profile alone says little about the return on a buy. [[czech-spread-model-comparison]] |
| The wind forecast drops *after* the auction | The new forecast increases residual demand. A short system with scarce marginal supply may reprice sharply. A liquid market can incorporate the news before a later order reaches it. | Align the news release, the first accessible quote and the exit. Check whether the revision predicts a change in mean price, a wider risk distribution, or neither. [Hirsch and Ziel, German intraday price distributions](https://arxiv.org/abs/2211.13002) |
| A large generator trips or a border constraint tightens | The same missing MW can have different price effects across quarters. A zone may also decouple from a neighboring zone with surplus supply. | Examine the outage notice, the pre-event spread between zones, available import capacity and historical auction depth for that slot. Keep the affected plant’s MW separate from MW already expected to be offline. [[auction-curves-and-joint-scenarios]] · [[market-watchlist]] |
| Prices jump between adjacent quarters of an hour | Hourly hedges or schedules can leave recurring quarter-hour imbalances while generation and load ramp continuously. The pattern itself evolves after market design changes. | Compare quarter-of-hour effects before and after a rule change. FfE found a visible sawtooth after the October 2025 move to 15-minute day-ahead products, with deviations declining during the following months. Pre-transition hourly data can exaggerate this trade. [FfE's January 2026 analysis](https://www.ffe.de/en/publications/sawtooth-pattern-on-the-day-ahead-market-effects-of-the-switch-to-15-minute-products/) |
| The cross-border book closes or a thin contract reaches its last trading minutes | A stale final trade or sudden loss of depth can make a calculated spread look large. A larger marketable order may eat through several price levels. | Track last-trade age, depth, volume and time to the applicable gate. Hirsch and Ziel found German intraday volatility depended on merit-order conditions, time to delivery and cross-border closure. Tail behavior depended especially on recent price changes and trading activity. [Original study](https://arxiv.org/abs/2211.13002) |

A useful modeling distinction is whether a driver changes the **expected spread** or the **size of a possible loss**. Test both on held-out delivery days. If a forecast revision improves upper and lower quantiles while leaving the mean unchanged, a strategy can use it to reduce volume in uncertain hours. It has supplied evidence about position size, even when it gives no reason to reverse the trade.

## Choose the two legs before calculating a spread

| Exposure | What makes the spread meaningful | What can prevent capture |
|---|---|---|
| Day-ahead to intraday, same quarter and zone | A worsening wind forecast can change the cost of buying back an earlier sale. See [[czech-spread-example]] for a dated Czech example. | Later VWAP is unknown when bidding, available depth may be smaller, and unmatched volume creates an obligation. |
| Midday to evening | A battery or shiftable load can move physical energy between delivery times. | Efficiency, power, duration and other commitments constrain the quantity. |
| Czech versus neighbouring zone | A generator selling Czech spot while hedged on German futures retains the difference in zonal prices. | Network congestion and different zone definitions affect the hedge. |
| Peak versus base | A retailer buying a flat hedge remains exposed if consumption concentrates in expensive hours. | Delivery calendars, holidays, daylight saving and stochastic volume alter the profile. |
| Power versus fuel and carbon | A thermal plant's clean spark spread approximates power price minus gas cost per electric MWh and carbon allowance cost. | Heat rate, starts, minimum output and ramp limits determine dispatch economics. |

For the last row, assume €35/MWh of gas heat, 50% electric efficiency, 0.20 tCO₂ per thermal MWh, and €70/tCO₂. Fuel costs €70/MWh electric and carbon costs €28/MWh electric. At €110/MWh power the gross spread is €12/MWh before variable operations and startup costs. These are illustrative inputs.

## What does a power future cover?

EEX lists cash-settled EEX-PXE Czech Power Futures with a 1 MW delivery rate. For an ordinary 30-day baseload month with 720 hours, a producer selling one future at €80/MWh earns €7,200 on the hedge if the contract settles at €70/MWh. Selling exactly 720 MWh physically at an average €70 earns €50,400, for €57,600 combined before fees, margin financing and taxes. A supplier buying power uses the opposite hedge direction. For the actual contract, use its specified delivery calendar, index and settlement procedure. [EEX Czech Power Futures specifications](https://www.eex.com/en/markets/power/power-futures)

A solar farm generating 500 MWh and earning €55/MWh on its output has €27,500 physical revenue. Adding the same €7,200 hedge gives €34,700. Its generation-weighted capture price differs from the €70 index, and generation differs from the 720 MWh contract volume. A separate market or currency introduces additional basis or FX risk. The futures position also generates cash requirements through margining before physical revenues arrive.

## Who bears the shape risk in a long-term power purchase agreement?

A power purchase agreement (PPA) specifies the buyer, price or index, duration and delivery profile. A physical agreement schedules electricity. A financial agreement can settle a price difference while the parties source or sell power separately. A fixed-price, pay-as-produced solar PPA fixes the price for each generated MWh. An industrial buyer still has to source evening consumption when the plant is offline. A fixed baseload commitment moves the mismatch onto the seller, who must source the missing evening MWh. A guarantee of origin can document the renewable attribute alongside the contract. It does not supply the missing evening electricity. [ACER's EU electricity market integration report, §1.2](https://www.acer.europa.eu/sites/default/files/documents/Publications/ACER-2025-Electricity-market-integration.pdf)

See [[czech-trading-day]], [[imbalance-and-flexibility]] and [[public-power-data]].
