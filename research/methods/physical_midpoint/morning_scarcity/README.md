# Morning sell guard from scarce forecast residual load

For the team’s **06:00–09:59 Prague morning**, halving native asks on unusually high forecast residual load earned **€3,426 over native V3 on 241 released 60 MW delivery days**. A €5 adverse move per changed net MWh leaves €1,895. Removing the two best dates leaves −€274 before stress and **−€1,550 after stress**. February 16 supplied €2,727, 80% of the total. The evidence favors keeping this guard on paper.

The rule did identify hours with more upside. Across 916 morning products with a full 28-observation history, 148 passed the scarcity threshold. Their realised settlement-minus-clearing spread averaged +€5.72/MWh and 57.4% were positive. The other 768 averaged +€0.90/MWh and 50.0% were positive. Only 31 selected hours changed dispatch, totaling 306 net MWh. The same guard gained €3,369 at published settlement and €3,484 under doubled feedback. At €15 per changed MWh it lost €1,166. Halving native asks in every morning hour lost €39,081. Halving the bid side in the same scarcity hours lost €19,440.

| Deliveries | Days | Selected hours | Dispatch changes | 4-hour guard vs native | At €5 | At €5 excluding two best dates |
|---|---:|---:|---:|---:|---:|---:|
| Aug–Sep | 61 | 26 | 5 | −€79 | −€364 | −€1,044 |
| Oct–Nov | 61 | 53 | 15 | +€1,507 | +€896 | −€634 |
| Dec–Jan | 60 | 40 | 3 | −€683 | −€823 | −€823 |
| February | 20 | 18 | 4 | +€2,621 | +€2,336 | −€395 |
| March | 31 | 9 | 2 | +€278 | +€188 | −€144 |
| April 1–8 | 8 | 2 | 2 | −€217 | −€337 | −€552 |
| All eligible | 241 | 148 | 31 | +€3,426 | +€1,895 | −€1,550 |

## Five-hour registration

The original outcome-blind registration interpreted the shorthand morning window as 06:00–10:59 Prague. It covers one additional product. On those five hours, 177 selections produced 40 changed dispatches and a gain of €7,918. At €5 the gain was €5,735. Removing the two best dates left +€603 before stress and −€1,138 after stress. The four-hour subset above applies the subsequently clarified team window. Each hourly auction clears independently, so restoring native for 10:00–10:59 reproduces that subset exactly. Neither version passes the combined cost and concentration test.

## Inputs and execution

1. For each original D−1 gate outlook, compute four provider-matched forecasts of load minus wind minus solar, in MW. Take their median, requiring four finite forecasts. Use only that delivery date’s saved forecast and verify its digest against the matching round’s predeadline server receipt. The V5 receipt certifies the raw source file. The signal uses the four physical forecasts directly.
2. Compare the residual forecast with the 90th percentile of the **previous 28 available** residual forecasts for the same Europe/Prague local hour, with linear empirical quantile interpolation. The forecast must strictly exceed the threshold. Local time conversion handles both daylight-saving transitions. The first verified source date is July 16, 2025. The first 12 scored August days fall back to native during history warmup. Available historical sources can skip days.
3. In selected hours reduce each of the ten original native ask rungs from 6 to 3 MW, retaining all existing limit prices. Replay every side control on its own. Use the recorded submitted book and official observations to remove our orders from the released curve. The observed clearing must reconstruct and the official side fills must lie within the reinsertion bounds. Re-clear each alternative against the same rivals, using rival-first allocation for any equal-price ambiguity.
4. Primary cash uses the published settlement adjusted by −€0.01843/MWh per additional net MW relative to our actual position. Include fixed and double feedback and stress of €5 or €15 per absolute changed net MWh relative to native. Concentration removes the two best daily paired changes separately before and after the execution stress. These are retrospective cash counterfactuals. The morning focus followed aggregate market observations.

The scored dates cover August 1, 2025 through April 8, 2026. Jan 24 lacked the original native book. Jan 28 and Feb 20–27 lacked a verified original gate source in this experiment. Run `evaluate.py` for the initial registration, then `four_hours.py` for the team window, using the same native/curve cache as the linked selective-short study.

[Four-hour period results](four-hours/summary.csv) · [Four-hour daily results](four-hours/daily.csv) · [Five-hour registration](registration.json) · [Five-hour period results](summary.csv) · [Individual gate observations, preceding dates, thresholds and hashes](gate-forecasts.parquet) · [Original hourly policy scores](hourly.parquet)
