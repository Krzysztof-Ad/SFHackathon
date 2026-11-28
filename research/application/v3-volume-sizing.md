# When should V3 change its hourly MW?

## Forward paper decision

Recorded on November 28, 2026, before the simulated July 13 bidding window. The first prospective single-row sample is July 13–24 inclusive. Score every one of those 12 dates, including no-change dates. Keep pinned V3's buy and sell prices. For each hourly product, compare the sign of the last 24 released hourly settlement-minus-clearing spreads' mean with the sign of the direct hourly spread forecast (`sp4`) in the frozen gate capture. Require 24 valid spread pairs. If both are positive, bid 20 MW to buy and 10 MW to sell. If both are negative, bid 10 MW to buy and 20 MW to sell. For disagreement, zero or missing evidence, keep 20/20. Apply the round brief's actual limits. A 10-row phase uses a separately specified native-ladder experiment.

Use the predeadline thermal capture and the recorded V3 book for each round. Compare against 20/20 V3 and a 15/15 control during the same agreement hours, 20/20 otherwise. Report cumulative EUR, paired daily wins, worst day, fills, gain excluding the best two days, and settlement-impact sensitivity. This is a paper decision. A profitable retrospective window alone does not qualify it for live use. [Sizing replay](../methods/replay_directional_size.py) · [Competition schedule](../../task/README.md#competition-clock-and-caps)

## What the released auctions show

The one-row benchmark uses the pinned V3 limits in the ordinary 20 MW books and the full V3 shadow for mixed trial books. Remove our actual orders and reinsert them to verify the official clearing price and both sides’ fills. Then re-clear every alternative against the same competitors. Outcomes use released settlement and include partial fills. The table uses three non-overlapping date ranges with complete curves, hourly books and gate features. April's features were reconstructed. The later periods use feature files saved before the real auction deadlines. The sizing decision was selected after those outcomes, so all three windows are retrospective. [Auction reconstruction](https://github.com/Krzysztof-Ad/SFHackathon/blob/228c0c6/research/methods/thermal_gate/auction.py) · [Direct spread and trailing features](https://github.com/Krzysztof-Ad/SFHackathon/blob/228c0c6/research/methods/thermal_gate/candidate.py)

| Simulated dates in 2025 | Full V3 | Spread-confirmed sizing | Same offered MW, symmetric | Gain over V3 after removing best two dates | Clearing-price trend sizing |
|---|---:|---:|---:|---:|---:|
| Apr 12–May 10 | €17,991 | €24,896 | €25,322 | −€5,971 | €11,251 |
| May 16–Jun 7 | €157,728 | €167,627 | €123,775 | +€5,364 | €161,231 |
| Jun 8–30 | €51,024 | €71,384 | €53,102 | +€4,663 | €79,099 |

For the overlapping **full June** summary, the spread rule earned €102,674 against €78,918 for V3 and €77,397 for the symmetric control. It beat V3 on 13 days, tied on 11 and lost on six. June 10 and 18 contributed €15,697 of the €23,756 gain. Cutting sell size on the 96 bullish hours contributed €17,236, cutting buy size on the 302 bearish hours contributed €6,521, and the other 322 hours used V3's full book. Rounding accounts for the €1 difference. Filled energy fell from 12,198 to 11,028 MWh. Worst daily P&L improved from −€21,439 to −€16,596. Assuming an additional net MW bought lowers settlement by €0.0187/MWh, the paired June lift was €23,989. This coefficient is an estimate. [Settlement sensitivity](curves-balancing-and-thermal-notices.md)

The clearing-trend comparison uses the change in the full-day mean day-ahead price from D−3 to D−2 and requires agreement with the same hourly direct spread forecast. It earned €108,644 in June, but it underperformed V3 by €6,740 in the earliest window. An absolute price rise can coincide with a profitable sale if settlement rises less than clearing. The public leaderboard also measures profit on both sides. Across 30 held-out next days, all 20 rivals gained on five preceding releases. Only two of those next days had positive spreads. [Leaderboard study and release timing](https://github.com/Krzysztof-Ad/SFHackathon/blob/4f2fdc08d9f024ec89a46bc3c2157916a2ea1ece/research/methods/physical_midpoint/breadth/README.md)

**Recent check before the prospective window.** On all eight settled July 1–8 books, full V3 earned €6,332, the spread rule €3,683 and the equal-offered symmetric control €3,682. The spread rule beat V3 on two days, tied on four, lost on two and shared its −€20,632 worst day. The clearing-trend rule earned €1,712. On July 3 the trailing spread was +€1.92/MWh and 11 hours had a positive direct forecast. V3 filled 20 MW of sells in each of those hours and earned €5,504 across them. Halving those sells cost €2,725 after re-clearing. The bullish part of the sizing rule accounted for −€2,955 across the eight July dates, compared with +€306 from the bearish part. Preserve V3 while grading the new papers. [Paired replay](../methods/replay_directional_size.py)

## What if both sides increase?

The actual book in the 20 MW phase already offered 20 MW on each eligible side. The cap is per side and product. Reducing the sell does not free capacity above the buy cap. The following June scenario preserves one order per side at V3's exact 20 MW-phase prices, even for hypothetical 40, 60 and 180 MW. Rival books stay fixed while our larger bids can change clearing and partial fills. The competition increases everybody’s cap together and V3 uses a ten-row ladder in the wider phases, so this table isolates the effect of size. [Fixed-quote size replay](../methods/replay_bid_size.py) · [Official limits](../../task/README.md#competition-clock-and-caps)

| MW per side | June P&L | With estimated settlement feedback | Worst day |
|---:|---:|---:|---:|
| 10 | €39,797 | €40,894 | −€10,661 |
| 20 | €78,918 | €78,837 | −€21,439 |
| 40 | €157,658 | €148,502 | −€43,079 |
| 60 | €238,793 | €211,721 | −€65,370 |
| 180 | €670,286 | €355,382 | −€202,167 |

To reproduce either table, pass the directory of a checkout containing the linked thermal auction module, the locally captured curve and gate-feature directory, and half-open UTC delivery dates. The scripts read the team ledger in SQLite read-only mode. For the entire June window use `2025-06-01 2025-07-01`. The public repository contains the methods and protocol. The local ledger and gate captures are required inputs. [Fixed sizes](../methods/replay_bid_size.py) · [Directional sizing](../methods/replay_directional_size.py)

A separate test maintained the normal ten V3 price levels and scaled rival orders for the wider phases. On 15 May dates, full 60 MW V3 earned €252,382 and directional 60/30 or 30/60 earned €253,549. Its worst day worsened from −€34,491 to −€35,395. On 23 June dates, V3 earned €64,198 and directional sizing €97,617. At 180 MW the directionally sized June book still lost €37,486 under the combined adverse assumptions. These are hypothetical wider-phase outcomes on earlier auctions. The native paper observer scores the actual wider markets separately. [Native ladders, covered dates, controls and stress assumptions](https://github.com/Krzysztof-Ad/SFHackathon/blob/9ba2623/research/application/directional-size-ladders.md)

See [[midnight-60mw]] for the pinned writer rehearsal and the effect of coordinated rival buying or selling at 60 MW.

## Result of the July 13–24 forward paper

All 12 consecutive books were recorded 47.3–50.5 seconds before the organizer’s deadline and re-cleared after release. There were 133 buy-favored, 55 sell-favored and 100 unchanged products. Full V3 lost €3,076 on 4,401 filled MWh. Directional sizing lost €897 on 3,791 MWh. Reducing both sides equally in the same agreement hours earned €1,965 on 3,686 MWh. Directional beat V3 by €2,179 and trailed the equal-offered control by €2,862. Its worst day lost €28,002, compared with €27,218 for V3 and €20,406 for the control. Removing its two best relative days turns its gain versus V3 into an €11,483 loss. This forward sample shows no incremental advantage for choosing the favored side. Keep V3 for actual orders. [Registered rule](https://github.com/Krzysztof-Ad/SFHackathon/blob/5ace9f8/research/application/v3-volume-sizing.md) · [Receipt and comparison implementation](https://github.com/Krzysztof-Ad/SFHackathon/tree/be76405/research/methods/physical_midpoint)
