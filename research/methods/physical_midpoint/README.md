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

## Reproduction

From this directory with the repository's locked Python environment, run the following commands. `grade.py` uses the saved official results and curve files once a round settles. `build_switch_panel.py` can rebuild the frozen retrospective panel from the dated thermal-study archive and read-only live ledger if available. The bundled panel supports the gate analysis independently. The optional capture script needs an open game, the single writer's accepted ledger and the round-matched frozen thermal input directory.

```sh
uv run python switch.py
uv run python grade.py
uv run python risk.py
uv run python switch_forward.py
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
