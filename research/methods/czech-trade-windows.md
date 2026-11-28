# What does a Czech quarter-hour exit look like on the public tape?

Protocol fixed before scoring, 28 November 2026. Take every 7th, 14th and 21st from January through November 2026. Use the vault’s 28-day slot mean through D−2 and neutral basket, strict €2/MWh signal hurdle, up to 12 buys and 12 sells at 1 MWh each. Compare the official combined quarter-hour index with native quarter-hour tape VWAP over the contract lifetime, from 90 to 30 minutes before delivery, and from 30 to 5 minutes before delivery. Include the earlier clock boundary and exclude the later one. Allocate up to 10% of each eligible print’s energy chronologically until the leg fills. Mark residual energy at the official index with €0, €10 or €50/MWh adverse adjustment. Charge €2 per original MWh round trip. Match all cases on the same days and legs. Audit combined index construction by allocating each hourly print’s energy equally across its four quarters. These are hypothetical allocations of observed trades.

## How much of the index result survived?

The neutral basket earned **€7,954** against OTE’s official standard-contract index across all 33 scheduled dates. Revaluing the identical 382 long and 382 short day-ahead legs at the lifetime VWAP of their exact quarter-hour contracts reduced net cash to **€2,543**. Every selected quarter had a native trade somewhere in its lifetime. The €5,411 difference arose before imposing any limit on available volume. Both scores include the same illustrative €2 per original MWh for the round trip. [OTE standard trades, example daily workbook](https://www.ote-cr.cz/pubweb/attachments/27/2026/month11/day07/IM_STANDARD_TRADE_07_11_2026_EN.xlsx) · [OTE annual standard-contract marks](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)

| Native quarter-hour exit window | Net € at window VWAP¹ | Legs with no prints | Fully allocated 1 MWh legs at 10% | MWh allocated out of 764 | Net €, residual adder 0 | Net €, adder 10 | Net €, adder 50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Contract lifetime | 2,543 | 0 | 762 | 762.76 | 1,128 | 1,116 | 1,066 |
| 90 to 30 minutes before delivery | 3,855 | 11 | 711 | 735.64 | 4,091 | 3,808 | 2,673 |
| 30 to 5 minutes before delivery | 5,077 | 130 | 66 | 223.12 | 6,925 | 1,516 | −20,119 |

¹ Window VWAP assigns a whole 1 MWh exit at the observed window’s average, even when reported energy is below 1 MWh. A completely empty window receives the official mark at zero adder. The other three cash columns allocate at most 10% of each successive print up to the obligation. Prints sharing a timestamp share that second’s VWAP. A forced residual purchase costs the official mark plus the adder in €/MWh. A forced residual sale receives the official mark less the adder. The official mark is itself a retrospective proxy for that residual. [Companion replay](replay_trade_windows.py)

Waiting until the final window left **540.88 MWh** to price elsewhere. Each additional €1/MWh of adverse residual cost removed €541 from the sample’s total cash, compared with €28 for the earlier window. At the €10 assumption, the earlier window made money on 22 of 33 days, with a worst day of −€194. The later window made money on 17 days, with a worst day of −€311. Each beat the same day’s official-index result on only one day. These dates sample three fixed days of each month. They do not estimate annual earnings. [Companion replay](replay_trade_windows.py)

## Why do the marks differ?

An hourly trade contributes exposure across four quarters. Reconstructing each quarter’s standard-market price by combining native prints with one quarter of each overlapping hourly trade’s **MWh** reproduced OTE’s official mark to within €0.00501/MWh in **3,058 of 3,168** delivery quarters. The median absolute error was €0.00249/MWh and the maximum €4.42/MWh. The largest gap occurred on 14 March. All 96 quarters on 7 June exceeded the half-cent tolerance, with a maximum discrepancy of €0.31/MWh that day. The cause remains open. We retained the published mark for all comparisons. An isolated 1 MWh quarter position cannot use an entire hourly order to unwind just that quarter without acquiring exposure in the other three. [OTE continuous intraday results](https://www.ote-cr.cz/en/short-term-markets/electricity/intra-day-market?date=2026-11-07) · [Annual workbook](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)

Treat 10% participation as a sensitivity parameter. These are trades between other parties. The workbook has timestamps, contracts, energy and prices, but it does not reconstruct quotes, queue priority, self-induced impact or the opposing side’s willingness to trade another MWh. Both buys and sells use the same observed tape. Lifetime chronological allocation also emphasizes early prints, whereas lifetime VWAP weights all reported energy. The entry uses day-ahead clearing prices and assumes the basket clears there. The €2 cost and adverse residual adders are assumptions. [Example tape](https://www.ote-cr.cz/pubweb/attachments/27/2026/month01/day07/IM_STANDARD_TRADE_07_01_2026_EN.xlsx)

## Does the hour-neutral auction-shape basket survive repricing?

This follow-up used the result in [[czech-spread-attribution]] to choose a second basket, then applied the same exits, dates and costs. At each gate, subtract each historical hour’s mean day-ahead price from each of its four quarter prices. Average those deviations over the 28 calendar days ending D−2 with at least 20 observations. Buy the quarter with the lowest forecast day-ahead deviation and sell the quarter with the highest when both clear the €2/MWh hurdle in opposite directions. The basket uses no historical intraday price to choose its quarters. It can trade one pair in each of 24 hours. The 33 dates also appear in the attribution study, so this checks a different exit assumption on overlapping dates.

For 699 pairs (1,398 MWh), official-index net cash was **€9,133**. Native lifetime VWAP returned **€1,153**. With €10/MWh adverse residual pricing, the 90-to-30-minute exit returned **€1,784**, and the 30-to-5-minute exit lost **€2,437**. On these dates the official index ranked the hour-neutral basket above the original daily pairs (€9,133 against €7,954). Both capped windows at the €10 residual assumption ranked daily pairs higher. For the earlier window this was €4.98 per original MWh for daily pairs and €1.28 for hour-neutral pairs. [Companion replay](replay_trade_windows.py)

| DA-shape hour pairs exit | Net € at window VWAP¹ | Legs with no prints | Fully allocated 1 MWh legs | MWh allocated out of 1,398 | Net €, adder 0 | Net €, adder 10 | Net €, adder 50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Contract lifetime | 1,153 | 0 | 1,391 | 1,394.78 | 52 | 20 | −109 |
| 90 to 30 minutes before delivery | 2,222 | 11 | 1,315 | 1,360.27 | 2,161 | 1,784 | 274 |
| 30 to 5 minutes before delivery | 4,440 | 296 | 119 | 386.88 | 7,674 | −2,437 | −42,882 |

¹ Same empty-window treatment and participation rules as the first table. Each basket is a separate replay against the same public prints.

## What if an early order keeps working until five minutes before delivery?

In this post-hoc extension, each leg can take up to 10% of prints from 90 to 30 minutes before delivery. Only that leg’s remaining energy carries into the following 25 minutes. This is one chronological pass over two adjoining windows with a single 1 MWh cap. The H−30 timestamp belongs to the second window. Prints at H−5 and later are excluded. The original basket and day-ahead legs stay fixed.

Any energy left at H−5 still has an obligation and a cash value. In the zero-adder scenario each remaining purchase or sale clears at the retrospective official index, including its full cash cost or proceeds. The adverse adder moves that price against the position. Contemporaneous quotes and actual closeout prices are unknown. Under a common adder, basket break-even equals total net cash at zero adder divided by total residual MWh. It measures how much aggregate cash the basket could absorb and is sensitive to a small residual denominator. [Companion replay](replay_trade_windows.py)

| Basket, 90 to 5 minutes | MWh allocated / intended | MWh left at H−5 | Fully allocated legs | Net €, adder 0 | Net €, adder 10 | Net €, adder 50 |
|---|---:|---:|---:|---:|---:|---:|
| Daily neutral pairs | 742.08 / 764 | 21.92 | 725 | 4,035 | 3,816 | 2,939 |
| DA-shape hour pairs | 1,369.15 / 1,398 | 28.85 | 1,332 | 2,174 | 1,886 | 732 |

Late prints covered another 6.44 MWh for daily pairs and 8.89 MWh for hour pairs after the earlier window. At the €10 residual adder, this increased net cash by €8 and €102 respectively. The participating prints also changed the exit price. Daily-pair cash at a zero adder fell by €56 when the additional prints replaced the index on those 6.44 MWh. [Companion replay](replay_trade_windows.py)

| Break-even common adverse €/residual MWh | Lifetime | 90 to 30 minutes | 30 to 5 minutes | 90 to 5 minutes with carry |
|---|---:|---:|---:|---:|
| Daily neutral pairs | 908.13 | 144.25 | 12.80 | 184.07 |
| DA-shape hour pairs | 16.08 | 57.27 | 7.59 | 75.37 |

## Reproduce

Extract the English annual market workbooks from the two OTE archives. The script reuses the vault’s neutral-basket and price-panel readers. It obtains daily English trade workbooks sequentially with the flag below, or reads existing files named YYYY-MM-DD.xlsx in the supplied folder. The forecast uses a minimum of 20 observed slot spreads in the 28 calendar days ending D−2. Dates were selected independently of scores. All had complete official marks for 96 quarters and a trade workbook. [2025 annual ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 annual ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip) · [Companion replay](replay_trade_windows.py)

```bash
python3 research/methods/replay_trade_windows.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx /tmp/sfh-trade-windows --download
```

Related notes include [[czech-adaptive-strategies]] and [[intraday-execution-and-flexibility]].
