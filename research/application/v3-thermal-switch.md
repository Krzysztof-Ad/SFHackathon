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

For the 23 May–June days, thermal gained €54,582 over V3 on the 12 days the rule selected. It also gained €806 on the other 11. The rule earned nearly all of thermal's uplift with roughly half as many switch days. It did not beat always using thermal over that window. The sign of the trailing mean matched the sign of the next day’s average spread on 10 of the 12 high-spread days. The usable decision uses the trailing mean alone. Removing the two best switching gains in each May/June block leaves very little of the advantage. A placebo that circularly shifted the switching dates within May 16–28 and May 29–June 9 earned at least the rule’s gain in 17 of 156 placements.

Each 20 MW book was independently inserted into the same released curve after removing the team’s actual orders. Competitor orders and settlement were held fixed. As a sensitivity, shifting settlement down €0.0187/MWh for each additional net MW bought reduced the May 16–June 7 advantage over V3 from €54,582 to €54,197. Doubling that coefficient left €53,813. The two 2024 half-years used separate models fitted before each opening gate and the organiser’s zero-team curves. Their historical volume and competitive conditions differ from 2025. [Settlement sensitivity rationale](curves-balancing-and-thermal-notices.md)

## Other gates

- A day-level median correction above €4.50/MWh between static and corrected clearing forecasts missed both April 24 and May 23. On May 13–June 7 it gained €19,030 over V3 and trailed always thermal by €43,490. [Clearing-correction gate](https://github.com/Krzysztof-Ad/SFHackathon/blob/a7b377a8f909d8cdbb6049157aa51598d1aec0fe/research/methods/thermal_gate/failures.md)
- Switching by residual-demand-to-announced-capacity bands produced gains concentrated in one or two days. The proposed coal-to-gas switch never activated under its stated fuel-price condition. This sample cannot establish its effectiveness. [Utilization and fuel-cost controls](https://github.com/Krzysztof-Ad/SFHackathon/blob/e958621/research/application/thermal-selection-gates.md)
- Switching to the two-stage physical book when its two forecast signals disagreed also depended on a few days. A weather-regime signal for choosing between V3 and physical does not establish a rule for choosing between V3 and the trailed thermal book.

## Predeadline paper run

June 12 is the first auction with a specific switch decision saved while open. The collector records both books, their common 24 products, the organiser’s clock, the round ID and the hash of the thermal inputs. The grader removes actual orders and checks the official clearing and fills before inserting V3, thermal, midpoint or the switched book. June 13 is the first genuine switch-on day. Its €11,162.37 underperformance against V3 is evidence directly against a live rollout. A separate confirmation experiment, registered after that loss, requires the current direct forecast and trailing mean to have the same sign. Only receipts that explicitly include this extra decision count toward its forward score. [Read-only collector](../methods/paper_hybrid_gate.py) · [Paired scorer](../methods/score_hybrid_gate.py)

The gate's 09:00–14:00 UTC solar disagreement ranked in the 91st and 99th percentiles of seasonally matched archive days on April 24 and May 23. The actual errors had opposite signs. The frozen physical predictor estimated midday errors of +277 and −1,708 MW respectively, versus realised +7,062 and −5,047 MW. On June 13 it estimated −838 MW and the realised error was +1,690 MW. On the measured competition sample a top-decile disagreement alert flagged eight large misses and thirteen false positives. Disagreement is useful for identifying uncertain hours, but it supplied neither a reliable trade direction nor the size of the coming miss.

The organisers record the accepted submission, revision, orders and clock. Their receipt does not identify a code revision. During ordinary baseline rounds the model attribution comes from observing the V3 writer at the gate. For mixed trial rounds the grader uses the V3 shadow committed before submission. Removing the three mixed control dates in the May 16–June 9 audit preserved the selected threshold and reduced its gain from €52,392 to €25,204. Later prospective receipts verify the exact official accepted book, phase caps, scheduled UTC products and 24 finite, released clearing–settlement pairs. A changed accepted revision invalidates that observation.

A separate paper alternative gives thermal weight `abs(previous mean spread) / (abs(previous mean spread) + 17.515647888183594)` and puts the rest on V3. It interpolates each limit price at the same 20 MW size. This avoids replacing an entire book when the spread crosses the threshold by a few cents. Across the 13 May 16–28 dates the blended limits earned €98,350, versus €63,394 for V3. From May 29–June 7 they earned €118,242, versus €94,334 for V3. This formula was chosen after examining these dates. Its first separately recorded paper weight is for June 20.
