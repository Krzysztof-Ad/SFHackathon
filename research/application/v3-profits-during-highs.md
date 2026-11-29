# Why V3 captures little of a high settlement premium

High means the 24-hour mean of hourly settlement minus day-ahead clearing exceeded EUR 10/MWh. A leaderboard release spans noon to noon. Forecast diagnostics below use UTC delivery days. Positive-spread hours reward net purchases; P&L is the sum of signed hourly MWh times hourly spread. A team can earn money overall while holding a small average short if it makes more in other hours.

## Observed profits on high releases

| Noon releases | High releases | Our average EUR | gex | Els Quantre Fantàstics | aLLMighty aLLMonds |
|---|---:|---:|---:|---:|---:|
| October 1–November 26, 2025 | 21 of 57 | 4,600 | 20,300 | 17,400 | 8,000 |
| February 2–25, 2026 | 8 of 24 | 817 | −18,016 | −3,200 | 3,454 |

The February figures use complete 24-hour releases and reconcile our own daily cash to the official score within EUR 3. Our mean net position during the eight highs was −0.9 MW. Over the ten February releases below −EUR 10/MWh, our average was +EUR 523 against gex −EUR 8,520, Els −EUR 17,158 and aLLMighty −EUR 14,810. The teams in the table are fixed across both samples. [Earlier daily returns](../methods/public-pattern-forward/broad-market-days.csv) · [February noon observations](../methods/v3-highs/february-noon.csv)

## Fills and forecast errors

The local reconstruction contains 3,888 hourly observations from ordinary 60 MW native books dated August 1, 2025–January 15, 2026. V3 posted ten equal 6 MW rows per side, EUR 4.50–35 from its estimated settlement. It finished flat in 28.2% of hours; in active hours the mean absolute position was 24.2 MW. Both sides can be posted and either side can fill. Across the 76 delivery days above +EUR 10, the reconstructed V3 spread prediction averaged +EUR 0.46 against +EUR 34.27 realised, and actual exposure averaged +2.07 MW. The 389 hours in the highest decile of settlement price had a mean spread of +EUR 80.49 and mean actual net exposure of +6.30 MW. Our EUR 291,442 there compares with EUR 1.88 million for a hindsight 60 MW long at published prices.

On the 57 autumn releases, regressions of team returns on 24 times mean spread gave effective long exposures of 18.5 MW for gex, 17.4 MW for Els, 1.6 MW for us and 0.9 MW for aLLMighty. The leaders' hourly fills are private. These slopes quantify how their returns moved in this sample and can also reflect when they traded. Conditioning on the realised spread describes the opportunity in hindsight.

Positive settlement surprises cost the first sell orders. Across 543 hours where clearing exceeded quoted fair by EUR 8–15, we averaged −20.36 MW, the spread averaged +EUR 4.79, and the book lost EUR 53,865. The correlation between the reconstructed day-ahead forecast error and the eventual spread was 0.038. That supports weak directional information in that error, but does not establish a percentage of fills caused by it.

## What a change costs

The 3,888-hour fixed-price illustration earned EUR 580,924 for the actual book. Adding 20 MW to every actual position would exceed the 60 MW buy cap in 215 hours. Clipping at 60 reduces the illustrative return from EUR 978,251 to EUR 934,703. Charging EUR 5 for each changed MWh reduces it to EUR 554,738, already EUR 26,186 behind the actual book before re-clearing. A fill charge is a sensitivity assumption. Exact replay must remove our existing book, reinsert the alternative and account for uncertain settlement response.

The stale-input reconstruction matched the accepted fair with EUR 6.28/MWh mean absolute error, versus EUR 8.54 with fresh inputs. Refreshing D−1 raised the high-day spread prediction to EUR 8.28; it also raised the low-day prediction to positive EUR 4.97 against actual −EUR 31.72. This justifies testing freshness on its own. It does not establish that stale inputs caused all of the fair error. [Pinned execution audit](v3-execution-and-pipeline-audit.md) · [Full V5/V3 gate experiment](v5-market-phase.md)

The controlled replay held native's actual limits, volumes and other choices fixed and moved only the center by the difference between the reconstructed fresh and stale forecasts. Every one of the 3,888 accepted hourly books reproduced official clearing and both side fills before applying the shift. Refreshing the center added EUR 127,377 at the published settlement, but lost EUR 102,815 relative to V3 after EUR 5 per changed MWh. The November 1–January 15 slice lost EUR 37,469 even before that stress. On a further seven complete January 16–22 days, native earned EUR 58,888 vs EUR 57,266 for the refresh, a loss of EUR 1,621 before stress. The average center movement was +EUR 2.81/MWh; the reconstruction refits monthly while the live writer schedules a refit after 24 additional completed hours.
