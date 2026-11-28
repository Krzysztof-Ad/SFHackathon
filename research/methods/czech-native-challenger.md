# Can a native quarter-hour model beat the existing Czech intraday basket?

**The locked challenger made €700 on the 16 primary dates and €918 on the 16 replication dates. It beat six of eight and five of eight active controls, respectively. Neither cohort reached the predefined large advantage of €2/MWh above its best control.** The best controls earned €777 and €1,544. Over all 32 dates, the challenger ranked first against the eight fixed controls by €54, or €0.07/MWh. This pooled comparison was calculated after the two separate tests. [Frozen rule and dates](https://github.com/Krzysztof-Ad/SFHackathon/commit/8d06fe8) · [Scoring code](replay_native_challenger.py)

## Results on the reserved tapes

The complete native tapes for all 32 dates were downloaded after the freeze at 12:12:45 UTC on 28 November 2026. They are disjoint from the 21 development tapes and the 12 previously examined August–November tapes. Both cohorts sample the same four months. The annual blended-index and DA history for these months had been used in earlier research. The new evidence is the realized cash under the native, time- and volume-constrained exit proxy. [Primary tape example](https://www.ote-cr.cz/pubweb/attachments/27/2026/month08/day04/IM_STANDARD_TRADE_04_08_2026_EN.xlsx) · [Replication tape example](https://www.ote-cr.cz/pubweb/attachments/27/2026/month08/day01/IM_STANDARD_TRADE_01_08_2026_EN.xlsx)

| Frozen rule or control | Primary net € | Replication net € | Primary stress € | Replication stress € |
|---|---:|---:|---:|---:|
| **Native-adjusted hourly pairs** | **700.37** | **918.37** | **−2,536.63** | **−2,256.13** |
| Published spread mean, daily ranks | 132.87 | 967.74 | −3,207.43 | −2,242.66 |
| Published spread mean, hourly pairs | 442.02 | 806.18 | −2,818.38 | −2,376.02 |
| Published spread median, daily ranks | −173.53 | **1,544.47** | −3,461.53 | −1,665.83 |
| Published spread median, hourly pairs | 725.14 | 604.11 | −2,550.26 | −2,538.09 |
| Historical DA shape, daily ranks | **777.14** | 787.98 | −2,559.26 | −2,382.62 |
| Historical DA shape, hourly pairs | 636.23 | 737.27 | −2,684.47 | −2,444.93 |
| One-week lag, daily ranks | 652.88 | −1,783.56 | −2,642.92 | −4,921.16 |
| One-week lag, hourly pairs | 461.88 | 1,032.73 | −2,863.22 | −2,079.17 |
| Original published hurdle, variable volume | 293.94 | 967.23 | −2,982.36 | −2,195.17 |
| No trade | 0 | 0 | 0 | 0 |

All eight ranked controls and the challenger bought 192 MWh and sold 192 MWh per cohort. The variable-volume hurdle traded 376 and 378 MWh. Holding the hourly pairing rule and published mean fixed, adding the native calibration improved primary net by €258.35 and replication net by €112.20. Against the best equal-volume control on each cohort, the challenger’s differences were **−€76.77 and −€626.09**, or **−€0.20 and −€1.63/MWh**. It beat those respective controls on 7 and 8 of 16 dates. The two paired 95% date-resampling intervals were −€2.52 to +€2.03/MWh and −€4.61 to +€1.02/MWh. Each conditions on the observed strongest control and resamples dates within month. [Scoring code](replay_native_challenger.py)

| Challenger risk and activity | Primary | Replication |
|---|---:|---:|
| Primary net €/original MWh | 1.82 | 2.39 |
| Positive dates | 11 / 16 | 11 / 16 |
| Worst single date | −€264.80 | −€211.15 |
| Maximum daily-close drawdown | €533.99 | €326.13 |
| Best date as share of total net | 57% | 45% |
| Residual MWh priced outside the tape | 4.13 | 2.56 |
| August / September / October / November net € | 258 / 653 / 33 / −244 | 363 / 105 / 392 / 59 |

For a snapshot check, compute the lowercase SHA-256 hex digest of each XLSX and write one line per cohort date in date order as digest, two spaces, filename, newline. The SHA-256 of those lines is `e5ab227f36cb061e0edd2b2864fd6d01f4b2f0fda41af33ba8b4b4a532e036a4` for primary and `fae8eb1a133579974f93ba7f92e058ed7c4b16c80fef367d87b958144bcdf249` for replication.

## Original development protocol


Development is restricted to the 7th, 14th and 21st of January–July 2026. January–March supply nine initial tape days. April–July supply twelve expanding-window validation days. The reserved delivery dates are the 4th, 11th, 18th and 25th of August, September, October and November 2026, except that 27 October replaces 25 October. The Czech clock change on 25 October produces 100 quarters, and 26 October would have an incomplete preceding-day 96-quarter feature. This calendar exclusion was decided before downloading reserved tapes. Their annual day-ahead and combined-index prices appeared in previous work. Their native tapes and native exit outcomes are reserved until a repository freeze. The previously studied 7th, 14th and 21st in those months are excluded.

Before inspecting development comparisons, fix the daily entry size to twelve distinct 1 MWh day-ahead buys and twelve 1 MWh sells, with earlier quarters breaking ties. Train on the *native* timed exit from H−90 to H−5, backfilling the residual at the official standard index. The challenger estimates the across-quarter shape of that spread using a ridge fit of historical price features and a shrunk slot-specific residual. A simpler challenger takes the published spread forecast plus the historical native-minus-official adjustment by slot. Both use only completed development tapes through D−2. Compare six combinations of these two entry models and three execution variants, chosen on total validation net cash. The variants are mandatory chronological 10% participation H−90 to H−5, or an additional earlier standing limit at €8 or €20/MWh of favorable movement from the known clearing price, followed by the same mandatory window. Earlier limits are fixed between H−240 and H−90, participate only in strictly through-price prints and receive the posted limit without price improvement. Both phases share one 1 MWh cap. Close any residual at the official mark plus €10/MWh adverse movement, charge €2/MWh round trip, and report a €10 fee plus €50 residual stress. Comparators include no trade, matched published spread ranks, the published variable-count hurdle rule and simple DA-shape ranks. Apply the winning exit variant to baseline entries as an execution-matched comparison. Gross positions and each residual remain in cash accounting.

## Development extension and independent-date replication

The original six combinations produced €521 for native ridge and mandatory execution against €298 for the published spread ranks and €578 for simple DA ranks. The early fixed limits reduced primary cash for all three of these entries. Before opening either held-out cohort, add two early limit variants for both native models. Every 15 minutes from H−240 up to H−90, use the immediately preceding 15-minute native print VWAP if it contains at least 1 MWh. Post a sale €5 or €15 above that VWAP, or a purchase the same amount below. Require the posted price to be at least €2 favorable to the known day-ahead clearing price. A strictly through-limit print in the next interval is credited at the submitted limit under the same 10% cap. Mandatory execution and residual valuation are unchanged. Select the highest net among all ten native combinations on the same 12 development validation dates. The additional four combinations were motivated by the initial development results.

The separate replication uses the 1st, 8th, 15th and 22nd of August through November 2026, substituting 3 November for 1 November. Test the same entries, parameters and execution assumptions on both 16-date cohorts. Define a large result in advance as at least €2 of additional net per original MWh against the strongest active matched-volume control, positive primary net cash and beating a majority of the active control rules. Assess each cohort independently. Report stress results, sample concentration and approximate uncertainty of paired differences from resampling whole dates. The short cohorts and previously studied official prices limit broader claims.

The four rolling-limit combinations did not improve the native ridge score on validation. Its best single day exceeded its total cash, motivating one final allocation comparison. For each native signal, require neutrality within each selected hour. Buy the best quarter, sell the worst and rank the 24 hours by predicted high-minus-low spread. Select the first 12 hours by that ranking, retaining 24 MWh gross. Add these two combinations with mandatory H−90 to H−5 execution to the ten already compared. No more native models enter selection. Include daily and hourly allocations of the four-week published mean, published median, week lag and negative within-hour historical DA shape as eight equal-volume controls. Count each named policy once, compare with the maximum of their realized totals within each cohort, and report the original hurdle and no-trade controls separately. If the prior-day DA curve is missing, use its trailing 28-day mean. If a seven-day spread is missing, the week-lag comparator falls back to the published mean.

## Selection frozen from development

The winner uses **hour-neutral, native-adjusted spread ranks and mandatory H−90 to H−5 participation**. Its forecast for a quarter is the 28-day mean published index-minus-DA spread through D−2, plus a shrinkage correction. For each of the historical development tapes, subtract the official quarter’s price from the native exit price under mandatory participation, with the official price assigned to residual energy. Average those corrections by quarter and multiply by n/(n+15), where n is the number of eligible development days. The correction for both holdouts stays fixed at the 21 January–July tapes. The published 28-day mean continues to update through the historical gate. Subtracting a common daily mean from the published forecast does not change the within-hour rankings. The winner submits no early limit. [Replay source](replay_native_challenger.py)

| Native entry | Mandatory H−90 to H−5 | Fixed €8 | Fixed €20 | Rolling €5 | Rolling €15 |
|---|---:|---:|---:|---:|---:|
| Daily native-adjusted ranks | €182 | −€1,338 | −€369 | €231 | €174 |
| Daily native ridge | €521 | −€1,373 | −€463 | €182 | €342 |
| Hourly native-adjusted ranks | **€629** | — | — | — | — |
| Hourly native ridge | €515 | — | — | — | — |

The selected rule beat eight of eight equal-volume controls in total, but beat the best by **€0.37 on 288 MWh**. Published hourly median earned €628.52 against the challenger’s €628.89. The original published daily rule earned €297.61. The challenger bought 144 MWh and sold 144 MWh, earned €2.18 per original MWh and left 14.88 MWh exposed to the assumed terminal adjustment. It gained on 9/12 dates and beat the hourly median on 6/12. The best day supplied 61% of cumulative net. The worst day and maximum daily-close drawdown were €209. The fee/terminal stress produced **−€2,271** against the hourly median’s −€2,232. A month-stratified date bootstrap placed the paired advantage over that selected comparator between −€0.63 and +€0.59/MWh (95%, 10,000 draws, seed 17). This interval conditions on the selected comparator and omits model-selection uncertainty. Development falls well below the predefined large-advantage threshold. [Replay source](replay_native_challenger.py)

OTE’s standard-trade report supplies the contract interval, execution timestamp, MWh and transaction price. A tape print cannot establish that our order could have joined it. Each policy runs separately against the same historical flows, and all remaining obligations receive the assumed terminal price. This is a paper execution proxy. The two previously studied annual workbooks supply the Czech DA and standard continuous index. [OTE daily report example](https://www.ote-cr.cz/pubweb/attachments/27/2026/month01/day07/IM_STANDARD_TRADE_07_01_2026_EN.xlsx) · [2025 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)

Run with the two English annual workbooks, in year order, and the daily OTE workbooks named YYYY-MM-DD.xlsx in the last directory. The development command expects the 21 cached January–July tapes. The two holdout stages use the same frozen rule. The optional download flag retrieves missing tapes from the relevant holdout cohort only.

```sh
python3 research/methods/replay_native_challenger.py development Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx /tmp/sfh-trade-windows
python3 research/methods/replay_native_challenger.py reserved Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx /tmp/sfh-trade-windows --download
python3 research/methods/replay_native_challenger.py replication Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx /tmp/sfh-trade-windows --download
```
