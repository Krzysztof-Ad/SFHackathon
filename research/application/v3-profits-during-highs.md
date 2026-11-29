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

## A leaderboard jump with identifiable exposure

In the 24 hours ending March 2, 2026 at 12:00 UTC, every hourly spread was negative, ranging from −EUR 168.53 to −EUR 66.51/MWh. At the 60 MW cap, selling 60 MW in every hour would earn EUR 150,253.35. gex, Els and aLLMighty each earned that amount to the cent in the official scoreboard change. Given the shared hourly marks and cap, any materially smaller net short in any hour would reduce the maximum achievable total. Their scores therefore identify effectively full short exposure for this release. Our average net was −29 MW and our actual book earned EUR 65,664.68, a gap of EUR 84,588.67 to each team.

At the March 3 noon release the same three scores again matched a constant 60 MW short (EUR 43,075.20), but three positive-spread hours make inference of individual fills non-unique. On March 4, the spread averaged +EUR 30.61/MWh; all three lost EUR 41,000–48,792 and V3 lost EUR 10,349. This is why a scoreboard jump and a positive physical market spread need different ticker names. [March 2 hourly fills and attainable maximum](../methods/v3-highs/march-02-hourly.csv) · [Official noon score changes](../methods/v3-highs/late-february-and-march.csv)

Re-clearing the pre-gate full V5 book against rivals' released curves for that March 2 window gives EUR 140,368.69, versus V3's EUR 65,664.68, with 672.3 changed net MWh. V5 would have captured much more of this short-side opportunity. Our prospectively recorded learned switch chose V3 for both delivery days overlapping the window, illustrating the difficulty of picking the parent in advance.

The isolated stale-input audit includes reconstruction code, gate assumptions and all 169 days of daily results. [Reproduction and daily evidence](https://github.com/Krzysztof-Ad/SFHackathon/blob/f8329e94711b8684fc0f269d20ee5b1b6d1df55b/research/methods/thermal_gate/failures.md#refreshing-the-previous-days-inputs)

We also tested whether to copy the last direction of leaders trading the full 60 MW. The public trigger required two of the prior top three rivals to earn within EUR 0.02 of the same constant full-cap position over a noon-to-noon interval. Seven such windows appeared through March 13; six had a board snapshot timestamped before the next submission deadline. Moving one 6 MW native limit toward their side in the next delivery auction lost EUR 6,086 versus V3 before costs and EUR 9,189 after modeled feedback and EUR 5 per changed MWh. The reversed signal also lost money. [Daily counterfactuals](../methods/v3-highs/cap-follow.csv) · [Replay](../methods/replay_leader_cap.py)

## Morning shorts in the 60 MW market

On March 1–31, V3 sold in 81 of 124 products from 06:00 through 09:59 Prague time. Those sales earned EUR 54,474 when settlement was below clearing and lost EUR 17,357 when it was above. The 09:00–09:59 product contributed EUR 8,416 of the losses and EUR 8,054 of the gains. Each earlier local hour earned at least EUR 10,365 net from sales. Prague moved to summer time during the sample; matching on 06–09 UTC would select different products.

Removing every morning sell from the auction would have cost EUR 68,750 over 239 native delivery days. Half volume cost EUR 32,942. On March 1–April 3 alone the losses relative to native were EUR 42,504 and EUR 20,838. Raising an outer morning buy when V5 predicted a premium added EUR 1,452 in March; all those additional fills opened or increased longs and none reduced the losing shorts. [Blanket reductions](https://github.com/Krzysztof-Ad/SFHackathon/blob/ebe64ccbec560747f7bb8878ee8ef9332d377604/research/methods/thermal_gate/failures.md#lower-morning-sell-exposure-at-60-mw) · [Morning bid fills](https://github.com/Krzysztof-Ad/SFHackathon/blob/40ffefd8e3f6ee7a64ce98abec5d9ab900aa81fb/research/methods/prague-morning-bid/README.md) · [Gate-conditioned sell reduction](../methods/morning-sells/README.md)

The April 11 noon public standings placed 2Good2BeTrue third at EUR 1,459,163.75, EUR 23,670.45 above fourth. The API confirmed this at 01:07:51 UTC on November 29. V3 release f0b3bba was the running writer. Our own score fell EUR 45,136 since the preceding noon release; the ranking improved because rival scores fell further. The Prague morning proposals were paper books. [Official snapshot](../methods/v3-highs/top-three-2026-04-11.csv)
