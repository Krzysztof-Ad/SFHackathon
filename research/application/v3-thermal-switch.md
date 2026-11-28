# When should the team switch from V3 to thermal?

V3 sets its single-hour limit around its forecast of the realised price, using a €4.50/MWh buffer. The **trailed thermal model** uses gas, coal and carbon to forecast clearing, corrects recent clearing errors by delivery hour, and moves its quote center with a spread forecast. That forecast weights the direct model 75% and the last 24 released hours’ mean spread 25%. The **two-stage physical model** instead predicts load, wind, solar and available thermal errors and blends the implied spread with V3. The three earlier bounded live trials used the two-stage physical model. The switches in this note are paper trades. [Live trial results](forward-model-desk.md#live-trial-with-v3-as-control) · [Frozen thermal and physical definitions](https://github.com/Krzysztof-Ad/SFHackathon/tree/a7b377a8f909d8cdbb6049157aa51598d1aec0fe/research/methods/thermal_gate)

## Why the models diverged

| Simulated date | Information available at the gate | What the auction and settlement revealed |
|---|---|---|
| April 24 | Previous 24-hour mean spread −€21.60/MWh. Direct thermal spread forecast averaged −€13.37 for the new day. | At 11:00 V3 bought 20 MWh. Thermal sold 20. Clearing was €108.90 and settlement −€82.45. Solar output exceeded its gate forecast by 7,423 MW. Thermal gained €49,488 against V3 across the day, including €21,256 from avoiding losing trades. |
| May 23 | Previous spread +€45.11. Direct forecast averaged +€2.71. Thermal's 10:00 buy limit was €28.48, compared with €5.67 for V3. | The hour cleared at €9.02 and settled at €203.49. Solar and wind fell short by 7,298 MW and 2,523 MW. V3 missed the buy. Thermal gained €20,025 across the day. |
| May 21 | Previous spread +€7.61. The models both favored selling. | The daily spread averaged approximately +€69. V3 lost €22,563 and thermal lost €27,286. Calling this a thermal regime would have increased the loss. |
| June 13 | Previous spread +€18.58. The new direct forecast averaged **−€3.95**. The threshold-only switch was recorded before the deadline. | The average spread reversed to −€21.74. V3 earned €10,950.74, thermal lost €211.63. At 16:00 V3 earned €1,474.81 selling while thermal lost the same amount buying. |

The large payoffs came from choosing the right side of a shortage or surplus. Gate-time models anticipated part of the direction. Actual solar output, settlement and other teams’ clearing volumes arrived after bidding. Treating the realised solar miss as a switch would use future information. [Hourly fills, physical errors and trade attribution](https://github.com/Krzysztof-Ad/SFHackathon/blob/a7b377a8f909d8cdbb6049157aa51598d1aec0fe/research/methods/thermal_gate/failures.md) · [Release rules](../../task/data-and-timing.md)

## A gate-time switching experiment

Use trailed thermal on all 24 products if the **absolute value of the preceding 24 released hours’ mean settlement-minus-clearing spread exceeds €17.52/MWh**. Otherwise use pinned V3. This is a signed mean followed by an absolute value. A day with alternating +€60 and −€60 hours averages to zero.

A one-split decision tree chose the feature and the exact threshold on April 12–May 10. The other inputs considered were absolute clearing-price correction, the direct spread forecast, and its agreement with the trailing direction. The learner capped each hourly training gain at ±€120/MWh and required a selected branch to stay profitable after excluding its largest development-day gain. Since the selected feature is shared by all 24 hours, the training sample contains 29 independent calendar groups at most. Removing the April 20–26 block disabled the learned switch entirely. The €17.52 boundary is a fitted hypothesis. [Training and replay](../methods/hybrid_gate.py)

| 20 MW, gross EUR on complete days | V3 | Always thermal | Midpoint of both bid and ask limits | Switch |
|---|---:|---:|---:|---:|
| April 12–May 10, rule development | 17,991 | 20,991 | 36,723 | 78,160 |
| May 16–28, 13 predeadline component books | 63,394 | 96,224 | 95,435 | 96,660 |
| May 29–June 7, 10 predeadline component books | 94,334 | 116,892 | 110,924 | 115,649 |
| 2024 H1, zero-team archive | 656,532 | 818,695 | 848,752 | 784,238 |
| 2024 H2 through December 30, zero-team archive | 346,533 | 1,056,181 | 887,158 | 897,770 |

For the 23 May–June days, thermal gained €54,582 over V3 on the 12 days the rule selected. It also gained €806 on the other 11. The rule earned nearly all of thermal's uplift with roughly half as many switch days. It did not beat always using thermal over that window. The sign of the trailing mean matched the sign of the next day’s average spread on 10 of the 12 high-spread days. Nineteen hours on selected days flipped from a V3 buy to a thermal sale or the reverse. Those flips contributed €34,130 of the €54,582 uplift. Another €15,098 came from 25 hours when only thermal filled. The other comparable hours contributed the balance. Removing the two best switching gains in each May/June block leaves very little of the advantage. A placebo that circularly shifted the switching dates within May 16–28 and May 29–June 9 earned at least the rule’s gain in 17 of 156 placements.

Each 20 MW book was independently inserted into the same released curve after removing the team’s actual orders. Competitor orders and settlement were held fixed. As a sensitivity, shifting settlement down €0.0187/MWh for each additional net MW bought reduced the May 16–June 7 advantage over V3 from €54,582 to €54,197. Doubling that coefficient left €53,813. The two 2024 half-years used separate models fitted before each opening gate and the organiser’s zero-team curves. Their historical volume and competitive conditions differ from 2025. [Reproducible archive replay](https://github.com/Krzysztof-Ad/SFHackathon/blob/18d3680/research/application/archive-thermal-switch.md) · [Settlement sensitivity rationale](curves-balancing-and-thermal-notices.md)

## Other gates

- A day-level median correction above €4.50/MWh between static and corrected clearing forecasts missed both April 24 and May 23. On May 13–June 7 it gained €19,030 over V3 and trailed always thermal by €43,490. [Clearing-correction gate](https://github.com/Krzysztof-Ad/SFHackathon/blob/a7b377a8f909d8cdbb6049157aa51598d1aec0fe/research/methods/thermal_gate/failures.md)
- Switching by residual-demand-to-announced-capacity bands produced gains concentrated in one or two days. The proposed coal-to-gas switch never activated under its stated fuel-price condition. This sample cannot establish its effectiveness. [Utilization and fuel-cost controls](https://github.com/Krzysztof-Ad/SFHackathon/blob/e958621/research/application/thermal-selection-gates.md)
- Switching to the two-stage physical book when its two forecast signals disagreed also depended on a few days. A weather-regime signal for choosing between V3 and physical does not establish a rule for choosing between V3 and the trailed thermal book.

## Predeadline paper run

June 12 is the first auction with a specific switch decision saved while open. The collector records both books, their common 24 products, the organiser’s clock, the round ID and the hash of the thermal inputs. The grader removes actual orders and checks the official clearing and fills before inserting V3, thermal, midpoint or the switched book. June 13 is the first genuine switch-on day. Its €11,162.37 underperformance against V3 is evidence directly against a live rollout. A separate confirmation experiment, registered after that loss, requires the current direct forecast and trailing mean to have the same sign. Only receipts that explicitly include this extra decision count toward its forward score. [Read-only collector](../methods/paper_hybrid_gate.py) · [Paired scorer](../methods/score_hybrid_gate.py)

All 12 consecutive June 12–23 decisions were saved 41–50 seconds before their deadlines. Six used thermal. Across the same 288 settled products at 20 MW, V3 earned €13,797.39, always thermal lost €25,177.98, the fixed V3/thermal midpoint earned €14,500.23 and the threshold switch earned €13,714.58. The switch finished **€82.81 behind V3**. Individual switch decisions ranged from approximately +€31,728 on June 18 to −€15,915 on June 19. The sign-confirmation variant, which had seven later predeadline decisions in this window, finished €15,662 behind matched V3. It missed the June 18 gain. Keep both switches in research.

The gate's 09:00–14:00 UTC solar disagreement ranked in the 91st and 99th percentiles of seasonally matched archive days on April 24 and May 23. The actual errors had opposite signs. The frozen physical predictor estimated midday errors of +277 and −1,708 MW respectively, versus realised +7,062 and −5,047 MW. On June 13 it estimated −838 MW and the realised error was +1,690 MW. On the measured competition sample a top-decile disagreement alert flagged eight large misses and thirteen false positives. Disagreement flagged uncertainty. Deciding whether to buy or sell still required a signed forecast. [Solar signatures and false positives](https://github.com/Krzysztof-Ad/SFHackathon/blob/36eae0538d904e267643f0b49f973c90969af846/research/methods/physical_midpoint/README.md#could-the-two-large-solar-misses-have-been-seen-at-gate)

The organisers record the accepted submission, revision, orders and clock. Their receipt does not identify a code revision. During ordinary baseline rounds the model attribution comes from observing the V3 writer at the gate. For mixed trial rounds the grader uses the V3 shadow committed before submission. Removing the three mixed control dates in the May 16–June 9 audit preserved the selected threshold and reduced its gain from €52,392 to €25,204. Later prospective receipts verify the exact official accepted book, phase caps, scheduled UTC products and 24 finite, released clearing–settlement pairs. A changed accepted revision invalidates that observation.

A separate paper alternative gives thermal weight `abs(previous mean spread) / (abs(previous mean spread) + 17.515647888183594)` and puts the rest on V3. It interpolates each limit price at the same 20 MW size. This avoids replacing an entire book when the spread crosses the threshold by a few cents. Across the 13 May 16–28 dates the blended limits earned €98,350, versus €63,394 for V3. From May 29–June 7 they earned €118,242, versus €94,334 for V3. This formula was chosen after examining these dates. Its first separately recorded paper weight is for June 20.

## What the V3/physical midpoint changed

From June 9–20, V3 bought 115 MWh and sold 4,818 MWh. With the same 20 MW per hourly side, the midpoint of V3 and the two-stage physical limits bought 778 MWh and sold 3,109 MWh. The full physical book bought 1,666 MWh and sold 2,238 MWh. V3’s directional exposure matters more than a small pricing error when a forecast surplus turns into a shortage. Those fills are observable after the auction. A tradable trigger must estimate the tilt from the proposed limits and a gate-time clearing forecast.

Across 12 predeadline books, this physical midpoint earned €10,326, versus −€40,732 for V3 and €16,574 for full physical. Its worst day lost €10,032; V3's lost €21,439 and full physical's lost €18,706. The midpoint retained €16,496 of its V3 advantage after removing June 10 and €1,757 after removing its two best dates. On the nine days common to the first thermal-switch comparisons, June 12–20, the midpoint earned −€11,821 against −€11,341 for V3. The full 12-day comparison and the nine-day overlap illustrate how much the start and end dates matter. [Frozen limits, fills and daily results](https://github.com/Krzysztof-Ad/SFHackathon/blob/475026c6ea17ff6c25a173ca2c045996e795be0a/research/methods/physical_midpoint/README.md#twelve-consecutive-prospective-rounds)

On the zero-team archive the high-spread group increased *relative* thermal profitability, but thermal was also profitable relative to V3 in the low group. Mean daily thermal-minus-V3 cash was +€1,240 versus +€436 in H1 (103 high and 79 low days), and +€5,152 versus +€2,084 in H2 (107 high and 76 low). This explains why switching beat V3 but trailed always thermal in both halves.

At larger hypothetical caps the switch traded a much wider risk range. Across 15 May days under scaled rival orders, the native 60 MW V3 ladder earned €252,382, the hard switch €360,216 and the smooth blend €321,256. Their worst days lost €34,491, €46,580 and €43,950 respectively. At 180 MW, two dates supplied €243,545 of the hard switch's €263,194 gain over V3. These simulations reweight inferred rival steps and hold settlement fixed. They do not establish a safe exposure for the real wider phase. [Books and transfer assumptions](https://github.com/Krzysztof-Ad/SFHackathon/blob/d4c6466/research/application/archive-thermal-switch.md)

A concentrated sell book was also tested as an hourly allocation rule. If V3 would sell in at least 18 of 24 hours at the corrected *forecast* clearing price, use the V3/physical midpoint for 06:00–17:00 UTC. Through June 22 this triggered on 44 of 67 comparable dates. It beat V3 by €65,114 but gave up €59,328 compared with applying the same daytime blend every day. This diagnostic was designed after inspecting June’s unusually short V3 positions. One-sided exposure explains the risk, but the 18-hour trigger missed profitable blending opportunities on other days.

## Where the team lost ground to fifth

Between 21:39 and 22:29 UTC on November 28 the team moved from eighth (€423,262) to tenth (€616,424). The score in fifth place rose from €500,522 to €772,210. Each of the 50 changes in team score matched exactly one noon-to-noon set of 24 released hourly P&Ls in the local official results, within €0.25. The team had mixed books on some dates. The fifth-place team can change between observations.

| Realised average settlement minus clearing | Noon-to-noon intervals | Our total change | Fifth-place score change | Effect on gap |
|---|---:|---:|---:|---:|
| Positive | 21 | −€106,271 | −€5,224 | Widened €101,047 |
| Zero or negative | 29 | +€299,433 | +€276,911 | Narrowed €22,522 |

The short bias gives a concrete research target: improve performance on prospective shortage days while preserving the gains on surplus days. This decomposition uses realised prices. It cannot select tomorrow’s policy without a separate gate-time signal. On simulated June 18 the team sold 480 MWh and lost €21,439. During June 21–25, sells earned €48,476 and buys lost €3,036. [Public leaderboard](https://hackathon.ana.secfo.dev/)

### Live check on June 30

We tested the physical midpoint at the normal 20 MW size in three rotating 06:00–17:00 UTC products. The other 21 products used the original V3 prices and size. Both full books were saved before the auction deadline. The live writer submitted the book once (round `944fd521-58ef-470e-ae83-5c494f3003a9`, revision 1), and the watchdog restored pinned V3 at 22:29:12 UTC. At 08:00 the new limits bought and lost €884.06; re-clearing V3 on that hour's curve gave a sale worth €882.83. The 12:00 and 16:00 prices changed, but their P&L matched. The completed book earned **€21,128.07**, versus **€22,894.97** for the simultaneously saved V3 control with the same settlement. The difference was **−€1,766.90**. Keep V3 as sole writer. [Trial implementation](https://github.com/Krzysztof-Ad/SFHackathon/tree/a6d0ffa30b34d68db111c6f09d75d5c5689f9920) · [Precommitted control grader](https://github.com/Krzysztof-Ad/SFHackathon/blob/36f1511/research/methods/thermal_gate/grade_mixed.py)

## Can recent settled prices learn a better blend?

We fitted the weight on the direct untrailed forecast to the latest 28 **complete and available** comparable delivery dates before each gate. The two settlement estimates were (1) the midpoint of the recorded V3 limits and (2) corrected thermal clearing plus the direct hourly spread forecast. The ordinary blend minimizes settlement prediction squared error with a weight between zero and one. A second fit includes the clearing forecast error during training, estimates its transmission to settlement in [0, 0.8], and analytically solves the expected-edge limit for each side at bid time. A fixed 50/50 blend controls for the value of fitting the weight. Both models clamp their center shift relative to V3 to €35/MWh. Their orders retain the 20 MW cap, with the original €4.50 expected-edge buffer. This retrospective study uses the existing March-frozen forecast, the V3 book or shadow, and full auction re-clearing. April 12–May 10 initializes the fitting history. [Rolling fit and quote replay](../methods/replay_conditional_blend.py)

| 2025 delivery days | V3 | Fixed half | Learned blend | Learned blend with clearing transmission |
|---|---:|---:|---:|---:|
| May 16–31 | €129,834 | €141,273 | €147,433 | €147,182 |
| June 1–30 | €78,918 | €109,063 | €87,649 | €107,646 |
| July 1–12 | €48,019 | €23,511 | €9,682 | −€3,937 |

During the July window the learned blend gave the alternative 95% average weight. The fitted clearing-transmission coefficient dropped from 0.78 in June to 0.32 in July. Settlement error fitted on preceding dates did not reliably capture the value of the newly filled trades. Retain V3 for execution. The weaker July books also argue against increasing the blend weight automatically when a prior month looks profitable.

## Why pinned V3 gained ground in July

The verified [baseline/v3-live tag](https://github.com/Krzysztof-Ad/SFHackathon/tree/baseline/v3-live) points to `f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff`, the release running through this period. On November 28 at 22:53:25 UTC the trading Mac also made a private, integrity-checked SQLite backup of its live ledger and a release manifest under `~/.local/state/sfhackathon/baselines/v3-midnight-20261128/`. The source tag preserves the strategy and runner. The ledger records the books, outcomes and inputs available by the backup time. Model fits continue on the pinned release's existing schedule.

| Six complete delivery days | Filled buys / sells | Buy P&L | Sell P&L | Total P&L |
|---|---:|---:|---:|---:|
| July 9–14 | 180 / 2,180 MWh | +€5,968 | +€13,515 | +€19,483 |
| July 15–20 | 1,021 / 1,040 MWh | +€22,502 | −€1,448 | +€21,054 |

On July 15–20 the six-day mean spread was +€13.90/MWh. Holding the period’s average signed position constant across hours would have lost €268. Differences in average position between days contributed +€10,801 and the alignment of hourly fills with spreads within each day contributed +€10,521. These are an accounting identity on the actual fills. A daily position includes which of V3’s offers the market chose to fill. This decomposition measures alignment and does not establish advance knowledge of the later spread. On July 9–14 the same three contributions were +€8,205, +€8,336 and +€2,942. [Official fill attribution and formula](../methods/attribute_live_rounds.py)

On **July 17**, V3 bought 280 MWh and sold 40. Its quote centers averaged €117.02/MWh, clearing averaged €106.28 and settlement €173.21. The book earned +€23,218. Solar averaged 2,402 MW below the auction forecast and load 876 MW above it. The frozen physical law attributed about +€46/MWh of the realised daily spread to solar and +€19 to load. On **July 18**, V3 bought 340 MWh, solar averaged 776 MW above forecast and the spread reversed to −€29.02/MWh. The book lost €11,686. On **July 19** it sold 380 MWh, solar exceeded forecast by 1,557 MW and the spread was −€22.39/MWh. The book earned €8,716. Realised weather explains the settlement after the auction. [Physical diagnostic](../methods/phase_depth.py) · [Model and empirically fitted physical law](https://github.com/Krzysztof-Ad/SFHackathon/blob/1305f20/research/methods/thermal_gate/physical.py)

V3's hourly quote-center mean absolute error against settlement improved from €42.38 to €36.77/MWh between the two six-day periods, while profitable filled hours fell from 76/118 to 59/104. Removing July 17 turns the second period's gain into a €2,164 loss. Preserve the working release and evaluate new models against those same hours and caps, including the reversals.

The subsequent rank change has a separate reconciliation. Official snapshots at 22:52 and 22:54 UTC showed the team moving from ninth (€683,445.77) to seventh (€695,139.41). The 48 released delivery hours from July 22 12:00 to July 24 12:00 UTC sum to exactly that €11,693.64 change. V3 earned €10,669.40 on 680 MWh of sales and €1,024.23 on 160 MWh of buys. July 23 contributed €21,310.46 when daily settlement averaged €62.87/MWh below clearing. The preceding half day lost €10,374. Gaians fell from €724,480 to €682,549 and nahé op(i)ce from €713,873 to €676,681 across the same two public releases, explaining the two places gained. [Public standings](https://hackathon.ana.secfo.dev/) · [Organizer’s team-results definitions](../../task/data-and-timing.md)
