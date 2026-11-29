# Midpoint between normal V3 and frozen thermal-physical limits

The candidate quotes one 20 MW order on each side of each UTC hourly product. Its bid is the arithmetic average of the normal V3 and frozen physical bids, rounded to four decimal places. Its ask is the independently rounded average of the two asks. The prospective protocol takes the next 12 eligible rounds, freezes the book before the deadline, and compares it with both input books at the same 20 MW size. The original thermal forecast is the `phys_buy` / `phys_sell` book. [Frozen source and model hashes](../thermal_gate/frozen.py) · [Capture implementation](capture.py)

For normal rounds the recorder reads the accepted V3 book and official acceptance timestamp from the local ledger. During a mixed live trial it requires the 48 full-cap V3 shadow rows, captured no later than the official acceptance and before the server deadline. It checks the physical paper receipt against the game, round, gate, deadline, model digests and all 24 products in the open brief. It saves both component limits, the midpoint limits and the physical source files before requesting a second server status to prove the midpoint book was saved while open. The paper collector reads the game API and local writer ledger. [Receipts and opening books](receipts/)

Each curve grade removes the team's entire actually submitted book at its actual volumes. Reinserting that book must reproduce the official clearing price and fills within the organizer's rounding tolerance. The grader then inserts each of the three full-size policies separately against the same other orders. Settlement is fixed at its published value. The counterfactual P&L therefore assumes the change of position does not itself change settlement. On a mixed trial date, actual team P&L is separate from the matched full-size V3 counterfactual. [Auction reconstruction](../thermal_gate/auction.py) · [Prospective grader](grade.py) · [Game rules](../../../task/README.md)

## Twelve consecutive prospective rounds

Across June 9–20, the midpoint earned **€10,326**, a gain of **€51,058 over V3** at the same 20 MW per side. Physical earned a further €6,249 and had a larger drawdown. The twelve predeadline books cover all 288 hourly products. Each reference V3 book was an accepted, normal, full-size submission. The server confirmed each saved midpoint 28.5–50.3 seconds before its deadline. Re-clearing the accepted V3 book reproduced official daily P&L within €0.03 on every day. [Open-round receipt index](capture-index.csv) · [Result and curve fingerprints](source-hashes.csv) · [Hourly positions and cash](hourly.parquet)

| Policy | Total P&L | Worst day | Daily-close maximum drawdown | Positive days | Buy / sell MWh |
| --- | ---: | ---: | ---: | ---: | ---: |
| Accepted V3 | −€40,732 | −€21,439 | €48,241 | 4 of 12 | 115 / 4,818 |
| Frozen physical | +€16,574 | −€18,706 | €31,653 | 6 of 12 | 1,666 / 2,238 |
| Midpoint | +€10,326 | −€10,032 | €18,258 | 6 of 12 | 778 / 3,109 |

The midpoint improved on V3 on seven dates. June 10 added €34,562 of the paired improvement. Removing that date leaves +€16,496. June 15 cost €17,359 relative to V3. The average paired gain was €4,255/day, with a 95% three-day circular block bootstrap interval from −€2,962 to +€11,895/day. The largest contributions by delivery hour came from 06–11 UTC (+€31,506) and 12–17 UTC (+€16,782). An adverse settlement shift of €5 per filled MWh leaves midpoint P&L at −€9,111, versus −€65,399 for V3 and −€2,947 for physical. These comparisons hold the published settlement fixed before applying the separate stress assumption. [Daily P&L](daily.csv) · [Risk and exposure](summary.csv) · [Paired uncertainty](paired.csv)

## Can a gate metric select V3 or physical?

The discovery study compared deterministic switches based on four quantities known when the round opens. The measures are the cross-provider standard deviation of forecast net load, the absolute change in the ensemble net-load forecast from the previous hour, the difference between the two quote midpoints, and disagreement between the frozen model's physical-only spread and its V4 spread estimate. Net load is inflexible load less wind and solar. For midnight's ramp the next forecast hour supplies the comparison; all 24 forecasts are published together. [Study design](switch-design.txt) · [Gate panel and paired returns](switch-panel.parquet)

For each measure the threshold was its April 12–May 11 discovery median. One rule chooses physical when the measure is high, another when it is low. Both use V3 in the other case. The eight rules were ranked by their worse average daily P&L gain over a static midpoint in the two discovery blocks, April 12–26 and April 27–May 11. Those blocks had 15 and 14 complete curve-matched days. The remaining evaluation used two chronological windows of 13 and 11 days. Outcomes and current-round curves entered scoring only. Each evaluated policy faced the same released curve and settlement. The source team had already studied selected dates under other policies, so these comparisons are retrospective. [Calibration scores](switch-calibration.csv) · [Frozen rule](switch-frozen.json)

The selected rule chooses the physical book when the absolute difference between `sp2physical` and `sp4` reaches **€4.733912/MWh**, otherwise V3. It earned €3,240 more than the midpoint in May 16–28 and €3,103 more in May 29–June 8. In the later window its drawdown was €9,456 versus €5,607 for the midpoint. Combined, the 24 days gave €264/day of relative gain, with a seven-day circular block interval from −€402 to +€962/day. Removing the two best paired dates changes the overall advantage to −€2,046. The same rule was registered with a server timestamp before evaluating any midpoint books recorded after June 13. Its later result is a secondary diagnostic derived from the precommitted component books; the recorded midpoint series is the primary comparison. [Cash, downside and paired differences](switch-results.csv) · [Block intervals](switch-uncertainty.csv) · [Server timestamp and rule hash](switch-precommit.json)

In the first later window, thermal beat V3 by €107/hour in the high-disagreement half and €23/hour in the low half. The corresponding second-window figures were +€17/hour and −€77/hour. The high-minus-low contrast for the selected gate was positive in the 06–11 and 12–17 UTC blocks in both windows, while its sign reversed between windows in the other two blocks. High provider disagreement and large ramps also marked groups with higher thermal-minus-V3 returns in aggregate, with heterogeneous within-block effects. Quote-center disagreement changed sign across the two later windows. These associations can arise from changing weather, hour mix, which orders fill and other participants' behavior. The experiment has no random variation in the weather features or counterfactual settlement with which to identify causal effects. [Gate groups](switch-regimes.csv) · [UTC-block contrasts](switch-blocks.csv)

The precommitted switch was eligible on June 14–20, when it selected physical in 89 of 168 products. It earned −€3,491, against −€13,553 for the midpoint, −€15,873 for V3 and −€14,833 for physical. Its daily-close drawdown was €12,551 versus €18,258 for the midpoint. The switch improved on the midpoint five of seven days. Its paired gain was €10,062, of which June 18 contributed €9,656. Removing that day leaves +€406. A longer independent sample is needed to distinguish sustained gate selection from a few favourable hours. [Secondary daily results](switch-forward-daily.csv) · [Chosen model by hour](switch-forward.parquet)

## Should concentrated V3 sales trigger a daytime midpoint?

The exploratory rule counts products where the pinned V3 sell limit is at or below the saved gate forecast of DA clearing. If at least 18 of 24 qualify, it uses the V3/physical midpoint on 06–17 UTC inclusive and V3 at other hours. Otherwise it uses V3 all day. The corrected DA forecast applies 65% of the average of three-day and seven-day prior same-hour forecast residuals. Same-day official clearing enters only the later curve replays. All policies quote 20 MW per side. The thresholds and hours were proposed after reviewing the June 9–20 directional exposure. The retrospective comparison includes the 53 days from the original switch panel, June 9–20 source books and all subsequently settled curves through June 23. May 11–15 lack complete matched inputs. [Gate correction](../thermal_gate/candidate.py) · [Matched hourly inputs and cash](short-day-panel.parquet) · [Reproduction](short_day.py)

| Evaluation dates | Gate fired | Concentration rule vs V3 | Concentration rule vs full midpoint | Fixed daytime midpoint vs V3 | Fixed daytime midpoint vs full midpoint |
| --- | ---: | ---: | ---: | ---: | ---: |
| April 12–30 | 12/19 | +€2,882 | −€27,355 | +€35,713 | +€5,475 |
| May | 17/26 | +€4,844 | −€13,904 | +€19,086 | +€338 |
| June 1–8 | 6/8 | +€3,674 | +€3,120 | +€7,996 | +€7,442 |
| June 9–20 | 8/12 | +€48,480 | −€2,578 | +€48,288 | −€2,770 |
| June 21–23 | 1/3 | +€5,234 | −€10,782 | +€14,323 | −€1,694 |
| All | 44/68 | +€65,114 | −€51,500 | +€125,406 | +€8,791 |

The sale-count estimate tracked the team's eventual short exposure (daily count correlation 0.77). On 35 of the 44 flagged dates V3 actually sold in at least 18 hours, and on seven of the 24 unflagged dates it did too. V3 sold in 20.8 hours on average when the rule fired and 12.4 hours otherwise. Restricting daytime midpoint to flagged days cost €60,292 relative to applying the same hours unconditionally. The concentration rule improved on V3 on 15 dates and worsened it on 16, using €1 as the tie tolerance. [Daily cash and predicted and actual sale counts](short-day-daily.csv) · [Window results](short-day-results.csv)

The fixed daytime midpoint earned €285,136 over 68 days, versus €159,730 for V3 and €276,344 for the full midpoint. It improved on V3 in 30 days, tied in 14 and lost in 24. Its best relative date supplied 28.7% of the total gain. Against the full midpoint, the daytime rule won 25 days, tied 14 and lost 29. Its worst paired result was −€4,798 on June 17 and its best was +€6,675 on April 20, accounting for 75.9% of the excess. The evidence for limiting midpoint to daytime is much narrower than the evidence for using it in place of V3. [Window-by-window counts, downside and best-day concentration](short-day-daytime-comparisons.csv)

Two further dates, June 24 and 25, settled after the first retrospective extract. V3 had 19 and 20 forecast-sale hours. The concentration rule and fixed daytime policy both earned a combined €30,560, versus €20,301 for V3 and €34,270 for the full midpoint. Including them extends the retrospective cohort to 70 dates. [Hourly supplemental inputs and re-cleared returns](short-day-june24-25.parquet)

The separate prospective daytime study starts on June 26 and registers the next 12 eligible books, with both bid and ask saved explicitly for every product and server time after the file is written. June 9–20 had predeadline full-midpoint inputs. Applying the daytime rule to those inputs remains retrospective because the specific rule was chosen later. [Daytime receipts](daytime/receipts)

### Newly timestamped daytime policy, June 26–July 7

All 12 consecutive books were saved with 46.3–50.0 seconds of server time remaining. Eleven used normal accepted V3 limits. The June 30 mixed trial used its full 20 MW V3 reference saved before the actual submission was accepted. Re-clearing that full V3 reference gives a different P&L from the official mixed position. The comparison uses matched 20 MW books for all 288 hours. [Receipts and original limits](daytime/receipts) · [Official curve and result fingerprints](daytime/source-hashes.csv)

| Policy | Twelve-day P&L | Positive days | Worst day | Daily-close drawdown |
| --- | ---: | ---: | ---: | ---: |
| V3 | +€52,137 | 9 | −€20,632 | €20,632 |
| Fixed 06–17 UTC midpoint | +€49,520 | 9 | −€20,632 | €20,632 |
| Full midpoint | +€44,476 | 10 | −€20,632 | €20,632 |
| Frozen physical | +€25,470 | 7 | −€20,632 | €25,259 |

Daytime finished **€2,618 behind V3** with five improved dates, six worse dates and one tie. The worst paired day was June 30 (−€12,687), the best July 7 (+€13,337). Removing July 7 leaves −€15,955. Daytime earned **€5,043 more than full midpoint**, with six wins, four losses and two ties. July 5 alone contributed €5,075 (101% of the net gain), leaving −€32 on the other eleven dates. The worst day relative to full midpoint was June 27 (−€2,572). The three-day block interval for average daily gain was −€3,172 to +€3,063 against V3 and −€539 to +€1,486 against full midpoint. The retrospective advantage over V3 did not repeat in this short forward cohort. [Daily results](daytime/daily.csv) · [Paired downside and concentration](daytime/paired.csv) · [Positions, cash and drawdown](daytime/summary.csv)

## Do public peer profits predict the next spread?

The public breadth study found 16, 14 and 15 correct signs on 30 later days using one, three and seven releases. Adding breadth to a learned trailing-spread forecast increased absolute error in all three windows. [Methods and results](breadth/README.md)

## Reproduction

From this directory with the repository's locked Python environment, run the following commands. `grade.py` uses the saved official results and curve files once a round settles. `build_switch_panel.py` can rebuild the frozen retrospective panel from the dated thermal-study archive and read-only live ledger if available. The bundled panel supports the gate analysis independently. The optional capture script needs an open game, the single writer's accepted ledger and the round-matched frozen thermal input directory.

```sh
uv run python switch.py
uv run python grade.py
uv run python risk.py
uv run python short_day.py
uv run python switch_forward.py
uv run python grade.py --daytime
uv run python risk.py --daytime
```

## Could the two large solar misses have been seen at gate?

For 09:00–14:59 UTC, compute actual solar generation minus its forecast using the pinned auction weights of 0.368, 0.070, 0.374 and 0.188 for the four providers. Compare mean provider spread, mean signed 1-hour-minus-9-hour and 1-hour-minus-17-hour run revisions and observed solar error with the 2023–24 organizer archive. Percentiles below use absolute MW divided by installed solar capacity. The seasonal comparison includes 122 archive days within 30 calendar days of each event's day of year. Further calculations cover all 730 complete archive midday windows. [Daily source panel](solar-daily.parquet) · [Event percentiles](solar-events.csv)

| Day | Solar surprise, MW | Physical model forecast of surprise, MW | Disagreement, MW and seasonal percentile | 1h−17h revision, MW and seasonal absolute percentile |
| --- | ---: | ---: | ---: | ---: |
| April 24 | +7,062 | +277 | 2,343 · 91st | −680 · 60th |
| May 23 | −5,047 | −1,708 | 3,049 · 99th | −2,110 · 96th |
| June 13 | +1,690 | −838 | 2,018 · 77th | −106 · 11th |

The first two errors were at the 100th and 93rd seasonal percentiles by absolute magnitude; June 13 was at the 38th. Provider dispersion flagged uncertainty on both extreme dates, whose actual surprises had opposite signs. April 24's signed revisions pointed downward, yet actual generation exceeded the weighted forecast by 7.1 GW. May 23's large downward revision agreed with its negative surprise. The frozen physical model recovered the sign on each of those days and substantially understated both magnitudes. On June 13 it got the sign wrong. Its reconstructed hourly physical spread matches the saved values to rounding on all three dates. [Frozen model reconstruction](solar-model-errors.csv)

Using the top decile of historical provider dispersion as an alarm for a top-decile absolute solar miss yielded 21 alerts over 126 eligible live days. Eight were true positives and 13 false positives, out of 23 large errors. June 13 sits at the 87th percentile of the full archive and would trigger a looser top-quartile alarm. The full-archive top-decile threshold does not fire that day. Signed correlation between dispersion and signed live solar error was 0.07. The revision-based alarms had even lower recall. Price limits and renewable forecasts were observed together in a single simulated world; the forecast disagreement does not identify a causal P&L effect. [Live precision and recall](solar-alarms.csv) · [Historical tail frequencies](solar-tail-frequency.csv)

## 60 MW native ladder studies

The August study separates day-ahead and spread forecast errors and records the frozen September 10–21 prospective one-sided sizing experiment. A different September 12 live trial shifted all original V3 limits by at most €5/MWh and added €2,203 on the same round. [One-sided sizing study](position_veto/README.md) · [September 12 live trial](v5-sep12/README.md)

## Public standings and October strategy studies

The top-three analysis estimates effective exposure to four six-hour spread blocks and checks the coefficients against October marks. The two registered October paper studies assess sale-only size reduction and whether a trailing relative-cash signal can choose between native and capped V5. [Public exposure estimates](public_exposures/README.md) · [October sizing result](sale_veto/README.md) · [Lagged trust rule](lagged_trust/design.json)

Adding frozen physical and relative day-ahead forecasts to block effects improved October public-return error for all three leading teams. For our own team the same inputs raised sign accuracy on actually filled hours from 48% to 59%. The lagged relative-cash selector underperformed both fixed books across its 12 subsequent gate receipts. [Exposure estimates with gate inputs](public_gate_exposures/README.md) · [Twelve-day model-trust results](lagged_trust/README.md)

Separate wind-disagreement and higher-capacity upside-tail studies compare an additional 6–12 MW of buy execution with native V3, a reversed adjustment and a fixed morning control. [Wind disagreement and morning persistence](wind_disagreement/README.md) · [Upward residual probability, severity and auction results](upside_tail/README.md)
