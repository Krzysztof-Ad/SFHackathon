# V3 auction allocation replay

V3 release `f0b3bba` remains the incumbent in the 20 MW phase. The one-row alternatives lost on prospective paper books. At larger caps the best conditional challenger retains ten rungs and the incumbent forecast. The plateau ladder led the ten-date frozen curve comparison at 60 MW. Full slope adjustment reduced the worst day. Both use the original V3 fair values and depend on the assumption of fixed settlement.

## Inputs and matching

The 2024 quote files reconstruct V3 revision `f0b3bba` with fits at each half-year's opening gate. The 2025 files start from actual accepted V3 books in the read-only local writer ledger. Trial books at 1 MW are excluded. Candidates use labels whose hourly ends are at or before D−1 12:00 UTC. The paper collector has the additional constraint that the marks must already be in the ledger when the book freezes.

For exact fill replays use the historical auction archive or the 14 locally cached live dates March 11–21 and March 27–29. The live calculation subtracts our accepted orders and inserts the hypothetical book while keeping all other bids and published settlement fixed. Reinstating actual V3 recovered €95,374.82 against official €95,374.83 across 336 hours. Gross curve P&L accounts for inserted-book clearing prices and partial fills. The €5 column shifts both limits away by €5/MWh and subtracts €5 per filled MWh. Same-tape paper marks use strict fills and may miss fills at equal prices. Both simulations fix other teams’ offers and settlement. [Gate and outcome timing](../../task/data-and-timing.md) · [Auction clearing rules](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

## One row, 20 MW cap

The conditional quote policy chooses independent offsets from 0, ±5, ±10 and ±15 EUR/MWh and checks that the book remains uncrossed. It values paired clearing and spread from the previous 14 gate-eligible days, weighting observations in the same six-hour block and half of the daily V3 fair-price rank more heavily. The objective averages gross and €5-stressed cash after winsorizing the training spread at ±€100/MWh and adds a 0.06 EUR penalty per unit of quote movement. The sizing rule uses a 28-day window and halves volume on a side whose stressed estimated edge is sufficiently negative.

| Window and execution | V3 gross EUR | Conditional gross EUR | V3 €5 EUR | Conditional €5 EUR |
|---|---:|---:|---:|---:|
| Feb–Jun 2024 curves | 634,833.60 | 613,925.13 | 311,800.84 | 338,783.40 |
| Jul–Sep 2024 curves | 347,979.44 | 261,345.75 | 186,666.62 | 93,906.11 |
| Oct–Dec 2024 curves | 1,368.06 | 284,823.68 | −119,230.17 | 93,983.52 |
| 14 cached March 2025 curve days | 95,374.82 | 130,173.82 | 66,391.20 | 100,420.42 |
| 28 accepted April 2025 books at fixed marks | 179,715.30 | 169,745.34 | 133,338.61 | 122,648.14 |
| Seven May 2–8 2025 books at fixed marks | −20,978.01 | −2,699.66 | −37,769.15 | −2,122.01 |

On the matched March curves the worst day stays −€25,005.18 and the sizing rule adds €4,391.70 gross. On April strict fills conditional reduces gross drawdown from €36,484.72 to €30,450.64 but gives up €9,969.95. Sizing adds €329.19 on April marks and loses €1,450.97 in €5 stress. The window sensitivity is substantial. On the seven May days the conditional gross advantage falls from €18,278.34 to €1,998.99 at 28 days and reverses to a €9,594.37 loss at 56 days.

## Later phases

Calling the order builder at `f0b3bba` with 24 eligible prices produced 48 total rows and one 20 MW row per product and side with 20 MW caps. It produced 480 total rows with ten 6 MW rows per product and side at 60 MW, and ten 18 MW at 180 MW. It takes limits from the round brief and drops levels outside the active price range. The native passive offsets are `30.5 * linspace(0, 1, 10)**1.35` EUR/MWh beyond the first fixed €4.5/MWh buffer.

The slope challenger keeps forecast fair values, near limits and ten equal rows. It multiplies the passive offsets by `clip(lambda / 0.0085, 0.60, 1.45)`. Lambda is the existing V4 physical utility regime estimate. The plateau-only variant caps the multiplier at 1, producing multipliers of 0.6 and 0.8 in the two lowest-slope regimes and 1 otherwise. Testing 2023 and 2024 curves separately supports the liquidity classification. At 60 MW the average unilateral impact in the five respective lambda buckets was €0.254, €0.333, €0.435, €0.883 and €1.258/MWh in 2023. The 2024 means were €0.222, €0.392, €0.519, €0.827 and €0.834/MWh. The valuation replay is retrospective because the existing lambda regimes used the historical archive and the plateau restriction came from the same evidence. [Ladder policy](../methods/v3_allocation_ladders.py) · [Phase caps](../../task/README.md#competition-clock-and-caps)

| 60 MW curve insertion | Native gross EUR | Slope gross delta | Plateau gross delta | Slope €5 delta | Plateau €5 delta |
|---|---:|---:|---:|---:|---:|
| Feb–Jun 2024 | 1,320,556.07 | +24,147.46 | +106,163.93 | +7,414.24 | +64,623.41 |
| Jul–Sep 2024 | 625,654.98 | +29,389.89 | +84,947.67 | +22,041.32 | +50,366.33 |
| Oct–Dec 2024 | 45,951.79 | +56,270.16 | +16,163.92 | +42,498.23 | −5,929.41 |
| 14 March 2025 curve days | 178,922.28 | +14,843.83 | +27,255.78 | +17,107.19 | +23,675.45 |

Native March 60 MW worst day was −€47,166.62 and slope −€46,664.05. Plateau worsened it to −€52,442.34. Gross maximum drawdown for plateau worsened by €23,869, €10,020 and €35,809 across the respective archive periods. The 28-day earned first-rung rule added €16,042.48 gross across March at the same worst loss with no drawdown change. It generally increased loss tails elsewhere. The circular seven-observation block sensitivity for March joins the cached dates across a gap, so it is descriptive. One 60 MW row added €102,191.35 gross in the March slice and worsened the worst day to −€75,220.63. For the Q4 archive, one 60 MW row lost €27,373.83 gross, with €529,523.21 drawdown. Native gross was +€45,951.79, with €254,468.35 drawdown. At 180 MW quote concentration increases downside more strongly, even though several concentrated books win on the gross March tape.

## Prospective captures

The 20 MW paper run used the original accepted V3 limits and three alternatives. The later-phase papers use the same fair prices at 60 and 180 MW. Each capture records the round receipt, capture time, scheduled cutoff logged by the writer and the frozen book. The collector reads the local ledger and log. It uses realised values only when they had reached the ledger and the hourly product had ended by the simulated gate. Counterfactual wider books face the published prices from the 20 MW phase. At the same prices, the native, plateau and full-slope books at 180 MW earn three times their 60 MW counterparts. The curve replay is the source for size-dependent execution in the earlier table. [Capture and scorer](../methods/paper_v3_allocation.py)

In the ten complete 20 MW paper dates from May 13–22, native V3 earned €55,736.08 gross and €35,115.86 under €5 adverse entry. The 14-day conditional rule earned €29,205.53 and €20,895.36, and the 28-day sizing rule earned €47,835.41 and €28,196.94. The first plateau capture was for sampled delivery May 18, 2025. It froze at 21:46:14.885 UTC on November 28, 2026, 44.9 seconds before the logged deadline. Its SHA-256 was `e0e86d90908227cebfff336885f8e0ff3bcfff2166d712893e07471463a8013b`. The six settled 60 MW books from May 18–23 yielded the following paired paper results.

| Strategy | Gross EUR | €5 adverse EUR | €15 adverse EUR |
|---|---:|---:|---:|
| Native | 23,370.25 | 13,067.09 | 375.88 |
| Plateau | 22,641.41 | 11,995.49 | −2,054.61 |
| Full slope | 21,565.03 | 9,473.61 | −1,695.89 |
| One rung | −34,805.11 | −24,499.30 | −16,648.20 |

The plateau rule lost €35,706.67 on May 19 compared with native's €34,302.64 loss. The best historical cash improvement also increased drawdown in several periods. These fixed-price results cover the first six captures.

## Reclear the frozen wider-cap books

In all 240 frozen hours from May 18–27, 2025, we removed the live 20 MW V3 orders from released auction curves and inserted each candidate exactly as frozen. Reinstating the live book recovered €19,990.07 versus official €19,989.96, with both recording 4,043.39 MWh. The larger orders cleared at their reinserted-book price, including partial fills. In the scaled-rival replay we increased each interior 20 MW step, within 1 kW, to the horizon cap at the same quote. The proxy found 1,849 buy steps and 2,247 sell steps after our orders were removed. These could include non-team orders and omit orders at other sizes or at a shared price. Scaling moves the auction price and cannot represent new rival limits, laddering or settlement feedback. The raw curves serve only to evaluate the already-frozen orders. [Frozen curve replay](../methods/paper_v3_allocation_curves.py)

| Cap | Book | Observed rivals gross EUR | Scaled rivals gross EUR | Scaled rivals €5 EUR | Scaled worst day EUR |
|---|---|---:|---:|---:|---:|
| 60 MW | Native | 85,653.38 | 70,143.18 | 39,480.15 | −34,491.22 |
| 60 MW | Front-weighted | 78,809.12 | 70,835.06 | 41,582.84 | −36,639.91 |
| 60 MW | Earned front weighting | 88,764.84 | 73,724.31 | 39,922.79 | −34,491.22 |
| 60 MW | Plateau | 101,728.35 | 86,683.25 | 48,705.27 | −35,509.96 |
| 60 MW | Full slope | 95,503.74 | 80,168.87 | 47,742.35 | −32,802.58 |
| 180 MW | Native | 237,919.59 | 160,351.38 | 103,216.10 | −71,962.24 |
| 180 MW | Front-weighted | 220,642.80 | 153,958.02 | 106,691.34 | −91,308.98 |
| 180 MW | Earned front weighting | 247,140.18 | 164,409.59 | 100,003.76 | −71,962.24 |
| 180 MW | Plateau | 282,976.81 | 180,151.66 | 116,527.18 | −77,585.57 |
| 180 MW | Full slope | 266,353.08 | 165,441.80 | 103,554.25 | −72,911.59 |

Front weighting places one third at the closest quote and divides the remainder across the other nine V3 rungs. Earned front weighting enables that allocation for a six-hour block and fair-price rank group only when earlier released payouts support it. It uses 28 days with at least 168 eligible hourly marks. The block’s expected advantage must exceed €0.25 per MW of cap, or €0.75 in a forecast slope above €0.01/MWh per MW. With scaled rival steps the plateau added €16,540.07 at 60 MW and €19,800.28 at 180 MW, at a cost of about €1,019 and €5,623 on the respective worst days. Two days, May 25 and May 26, supplied €10,764 of the 60 MW edge through May 26. The ten-day sample predates the actual change in phase limits. [Conditional sizing](../methods/v3_allocation_ladders.py)

An illustrative settlement stress charges €0.06 per filled MWh for each MW of change from the official signed position. On the 14 March curve days at 180 MW this gave €355,326 for the native ladder, €289,381 for one rung, €369,580 for three rungs and €385,745 for the plateau rule. An adverse €0.10/MWh per MW moved the one-rung strategy from €770,436 before that stress to −€31,323. This coefficient is a sensitivity assumption. The competition does not publish the settlement feedback. [Market design](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market)

## Cross the physical fair value with V3 ladder widths

The center is the accepted V3 one-row midpoint or the archived two-stage physical paper center, `corrected_DA + clip(2 * blended_spread, -35, 35)`. Both use a €4.50/MWh near buffer and ten equal rungs. The native and full-slope offsets from the previous comparison apply to each center. The original one-row physical experiment used a wider buffer, so this isolates the center and wider-phase width effects. [Physical model and gates](https://github.com/Krzysztof-Ad/SFHackathon/blob/5644d00df68a5251b5b3e04753011fab2ad4eb46/research/methods/thermal_gate/README.md) · [Cross replay](../methods/replay_v3_physical_ladders.py)

Fifteen May 16–31 delivery dates matched full original V3 books, released curves and physical Parquets with predeadline server receipts and matching SHA-256 hashes. Our May 28 book used mixed sizes. The physical centers were frozen prospectively and the wider ladder cross was assembled for this replay. V3 reinsertion recovered €114,243.88 on 6,343.39 MWh versus official €114,243.78 on the same volume. Rival scaling marked 2,733 buy steps and 3,464 sell steps. Settlement stays fixed in every replay.

| Cap | Center | Width | Observed rivals gross EUR | Scaled gross EUR | Scaled €5 EUR | Scaled €15 EUR | Scaled gross worst day EUR |
|---|---|---|---:|---:|---:|---:|---:|
| 60 MW | V3 | Native | 287,038.74 | 252,382.29 | 169,507.85 | 52,257.62 | −34,491.22 |
| 60 MW | V3 | Slope | 310,723.42 | 275,927.80 | 190,521.11 | 59,301.17 | −32,802.58 |
| 60 MW | Physical | Native | 350,003.73 | 314,612.99 | 207,244.33 | 56,856.83 | −68,633.95 |
| 60 MW | Physical | Slope | 350,171.09 | 317,433.41 | 226,412.59 | 81,995.23 | −68,313.94 |
| 180 MW | V3 | Native | 817,241.92 | 594,839.91 | 395,846.61 | 109,812.17 | −71,962.24 |
| 180 MW | V3 | Slope | 894,933.07 | 633,529.61 | 422,593.94 | 113,572.82 | −72,911.59 |
| 180 MW | Physical | Native | 1,004,446.63 | 696,357.90 | 432,401.40 | 120,798.77 | −208,237.92 |
| 180 MW | Physical | Slope | 1,011,673.91 | 731,285.71 | 516,383.29 | 167,857.57 | −205,612.47 |

At 60 MW with scaled rivals, V3 slope led native by €23,545.50 gross. Excluding its own two best paired days leaves +€2,513.46 gross and +€5,474.02 under €5 stress. Its gross drawdown improved from €34,491.22 to €32,802.58, and its €15 drawdown rose from €24,752.91 to €25,338.77. Physical slope led by €65,051.12 gross. May 30 and May 23 contributed €72,281.74, leaving −€7,230.62 from the other 13 days. Physical slope lost €68,313.94 on May 21 against V3 native’s €22,904.91 loss. At 180 MW under rival scaling, physical slope’s gross drawdown reached €214,457.40 versus €71,962.24 for native V3. V3 slope is the stronger 60 MW paper comparison for downside. The full-cap physical fair value has concentrated gross support across the 15-day sample.

The wider-phase capture waits for a thermal `centers-YYYY-MM-DD.parquet` and server-time receipt generated by the organizer SDK. It reads the same round’s accepted native V3 ladder from SQLite, checks ten equal-volume rungs and price spacing, derives all four paper books, then calls the SDK status endpoint to verify that the same auction is open with more than two seconds remaining. The capture uses the actual brief’s symmetric caps and quote bounds. It writes immutable local JSON and its SHA-256. [Wider-phase paper capture](../methods/paper_v3_physical_ladders.py)

## Reproduce the replay

Generate the V3 hourly quotes using the pinned comparison script and pass them to the one-row and curve replays. For the cross replay, `PHYSICAL_CENTERS` and `PHYSICAL_CURVES` refer to the frozen May inputs. `PHYSICAL_WATCH` is the live read-only thermal collector directory. In the commands below `ARCHIVE` is the organizer archive directory, `LEDGER` is the existing writer ledger, `CURVES` is the directory of cached live curve Parquets, and `PAPER` is an output directory outside the repository. The live curve comparison requires files with the same coverage to reproduce the 336-hour numbers. [Historical quote reconstruction](../methods/replay_model_combination.py) · [One-row replay](../methods/replay_v3_allocation.py) · [Curve replay](../methods/replay_v3_allocation_curves.py) · [Physical depth replay](../methods/replay_v3_allocation_depth.py)

```sh
uv run --locked python research/methods/replay_model_combination.py 2024-01-01 2024-12-31 \
  --archive "$ARCHIVE" --hourly /tmp/v3-allocation-2024.csv
uv run --locked python research/methods/replay_v3_allocation.py \
  --historical-quotes /tmp/v3-allocation-2024.csv
uv run --locked python research/methods/replay_v3_allocation_curves.py \
  --historical-quotes /tmp/v3-allocation-2024.csv --archive "$ARCHIVE"
uv run --locked python research/methods/replay_v3_allocation_curves.py --ledger "$LEDGER" \
  --live-curves "$CURVES"/curves*.parquet --settlement-penalty 0.06 0.10
uv run --locked python research/methods/replay_v3_allocation_depth.py "$ARCHIVE"
uv run --locked python research/methods/paper_v3_allocation.py watch --ledger "$LEDGER" --output "$PAPER"
uv run --locked python research/methods/paper_v3_allocation.py score --ledger "$LEDGER" --output "$PAPER"
uv run --locked python research/methods/paper_v3_allocation_curves.py --ledger "$LEDGER" \
  --papers "$PAPER" --curves "$CURVES"/curves*.parquet
uv run --locked python research/methods/replay_v3_physical_ladders.py --ledger "$LEDGER" \
  --centers "$PHYSICAL_CENTERS" --curves "$PHYSICAL_CURVES"/curves*.parquet
uv run --locked python research/methods/paper_v3_physical_ladders.py --ledger "$LEDGER" \
  --centers "$PHYSICAL_WATCH"/multirow --output "$PAPER" --seconds 900
```

[[auction-challengers]] · [[auction-bidding-and-evaluation]] · [[thermal-selection-gates]] · [[archive-thermal-switch]] · [[daylight-midpoint-ladders]] · [[directional-size-ladders]] · [[synoptic-live-replay]]

The [first 60 MW auction cohort](first-wider-phase-grading.md) registers native, directional, equal-offered, tighter native, and daylight midpoint papers before release and validates their benchmark against official 480-rung results.

The [price-preserving execution replay](price-preserving-execution.md) compares small inward and directional volume changes on both native V3 and capped V5 prices using the September 10–25 chronological holdout.

The [weekly auction-cash model](learned-auction-cash-shifts.md) uses exact ±€5 cash targets to evaluate a gate-time quote translation, with a separate predeadline prospective cohort.
