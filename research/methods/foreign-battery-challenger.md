# Can an hourly price model with a quarter-hour adjustment transfer to two other markets?

## Held-out results for Austria and Belgium

**The 28-day same-quarter average earned more than the frozen structural challenger in both auctions.** It earned €2,088 more in Austria and €3,155 more in Belgium at €4/MWh wear, and the advantage persisted at €12/MWh. The challenger beat five of seven active comparators in Austria and four in Belgium. Both markets contained the same 223 eligible delivery dates from the 1 April–25 November 2026 test interval. The latest delivery date included was 25 November. The models were frozen at commit `fc5ea63` before either pair of source files was retrieved. The only subsequent model fits used each zone’s preceding history, as specified. [Frozen source and protocol](https://github.com/Krzysztof-Ad/SFHackathon/commit/fc5ea63)

| Daily schedule | Austria net €4 | Austria net €12 | Belgium net €4 | Belgium net €12 |
|---|---:|---:|---:|---:|
| No trade | €0 | €0 | €0 | €0 |
| Fixed overnight/evening | €8,557 | €5,346 | €7,010 | €3,799 |
| Previous day | €63,227 | €55,523 | €66,938 | €59,472 |
| Previous week | €64,252 | €56,546 | €66,767 | €59,218 |
| 28-day same-quarter mean | **€68,841** | **€60,943** | **€71,767** | **€64,373** |
| 30-day same-quarter mean | €68,565 | €60,631 | €71,573 | €64,173 |
| Direct weather-aware booster | €66,613 | €59,487 | €69,617 | €62,871 |
| LEAR-style weather model | €66,549 | €58,178 | €66,936 | €59,109 |
| Frozen hourly + quarter-shape blend | €66,753 | €58,991 | €68,611 | €61,046 |
| Perfect foresight on the same grid | €80,981 | €73,303 | €81,370 | €73,886 |

The Austrian challenger earned 0.31% above its €66,549 active-comparator median and captured 82.43% of oracle net cash. It bought 1,077.97 MWh, discharged 970.18 MWh and earned €70,634 before wear. Its 222 profitable days left one loss of €19.46, also its peak-to-trough daily-close drawdown. The Belgian model earned 2.50% above its €66,938 median and captured 84.32% of the oracle. It bought 1,050.69 MWh, discharged 945.62 MWh and earned €72,394 before wear. All 223 days made money and its worst day earned €9.57. The €12 column charges more wear on the €4 schedules, including the displayed oracle schedule. [Frozen replay](replay_foreign_battery.py)

The 25% cash hurdle exceeded the model’s feasible upper bound in each market. At €4 wear, achieving it would require €83,186 in Austria and €83,672 in Belgium. Even seeing every clearing price before placing orders produced only 21.69% and 21.56% above the respective medians. Six wins out of seven were still required for the separate 75% rank threshold. Neither threshold changed after release. Absolute cash assumes daily price-taking execution of the entire precommitted auction schedule. These figures apply to the modeled asset and dates. [Frozen replay](replay_foreign_battery.py)

## Protocol before foreign data access

Use 1 MW / 2 MWh, empty at both midnight boundaries, 90% round-trip efficiency and €4 wear per discharged MWh. Score €12 wear on the identical schedule. Reuse the Czech battery state grid and action set. Compare no trade, the fixed overnight/evening schedule, D−1 and D−7 prices, 28-day and published-style 30-day same-quarter means, direct weather-aware gradient boosting and a weather-aware LEAR-style daily model. The oracle uses actual auction prices with the same constraints.

Choose among three structural hypotheses in the Czech zone on total net cash over the April–November 2026 monthly walk-forward folds: (1) hourly boosted price with recent mean quarter shape, (2) hourly boosted price with a quarter-shape regression conditional on hourly price ramps, or (3) the latter with the two shape estimates averaged. Each month's models can access past target prices through its preceding day. After selection, freeze one formula for Austria and Belgium, downloading their data only after the freeze. In each zone, use its own market history and the capital's ICON previous-day-two forecast. Score ordinary common eligible days from 1 April–25 November 2026. Input history starts on 1 October 2025. Report realized net, stressed cash, the median active comparator and strongest comparator, the fraction beaten, worst day, drawdown and oracle capture. Meaningful improvement requires about 25% above the median active comparator and beating at least 75% of active comparators. The two zones share a coupled market and many delivery-day shocks.

## Czech development result and frozen model

Across 223 eligible Czech days, adding the 28-day historical quarter profile to the forecast hourly level earned €69,330 after wear. Using the ramp regression earned €69,901. The equal-weight blend earned **€69,965**, so it is the sole structural candidate carried into the foreign replay. It earned €62,215 at the €12 stress, had a worst day and drawdown of €23, and captured 83.3% of the €83,959 Czech oracle. It beat four of seven active methods. Its advantage over their €68,608 median was 2.0%, and it trailed the strongest comparator, the €72,153 28-day mean. The Czech selection thus fell short of both transfer success thresholds on development. [Replay](replay_foreign_battery.py)

The boosted hourly model pools all hours in a zone. It uses daily and same-hour local price history at lags 1, 2, 3 and 7, the 28-day profile, local clock and calendar, and that day's ICON temperature, wind and solar forecasts. A four-output ridge learns how quarterly prices depart from the hour mean conditional on adjacent hourly price changes, forecast solar ramps, time of day and the recent quarter shape. During training it uses historical observed hourly prices to learn the conditional shape. At the decision gate the booster supplies hourly prices for those ramp features. The chosen rule averages the resulting centered four-quarter adjustment and the historical 28-day adjustment. All schedules are fixed before actual delivery-day prices are used for cash. The oracle applies the same discretized optimizer. [Czech battery constraints](czech-battery-dispatch.md)

The direct quarter-hour booster uses the same weather, calendar and lag types. The LEAR-style comparator uses all 24 hourly prices from D−1, −2, −3 and −7, the three weather profiles from D, D−1 and D−7, and seven weekday indicators. Its 96 direct quarter fits use training-only standardization and a fixed Lasso penalty of 0.05 on standardized targets. These adaptations let both models use the same archived inputs. The 28- and 30-day means use available same-quarter observations in their calendar window, requiring 20. Eligibility requires all 96 observed prices, complete auction input profiles, complete required weather profiles and usable rolling means. Clock-change and required lag days can consequently drop out. [LEAR paper](https://arxiv.org/abs/2008.08004) · [Authors’ LEAR implementation](https://github.com/jeslago/epftoolbox/blob/master/epftoolbox/models/_lear.py)

The published 30-day SMA uses the last 30 same-hour prices. In Sardinia over 2020–24 it captured 89.35% of the same study’s oracle for a two-hour battery, and singular spectrum analysis captured 96.9%. Its baseline has no conversion loss or transaction costs, permits cross-day inventory and uses hourly clearing. Tadayon et al. reported 28.27% missed revenue without ageing costs and 84.84% with ageing costs in a separate battery dispatch experiment. These percentages describe different opportunity sets. Modo’s German two-hour commercial index also spans intraday, FCR and aFRR markets and models a representative asset. A comparison of dispatch skill requires identical historical prices, information timing, operating constraints and revenue streams. [Sardinia study, §5.1](https://www.mdpi.com/1996-1073/18/13/3309) · [Tadayon et al.](https://www.dfki.de/en/web/research/projects-and-publications/publication/16172) · [Modo German index methodology](https://modoenergy.com/research/en/me-bess-de-1h-2h-4h-germany-battery-bess-benchmark-live-terminal-virtual-asset-simulation-may-2026)

## Inputs and rerun

Select with the Czech OTE workbooks and Prague weather. For the foreign replay, supply Energy-Charts auction JSON with Unix quarter starts and EUR/MWh prices, plus Open-Meteo previous-runs JSON with Unix hours and the three `previous_day2` ICON forecasts at Brussels (50.85, 4.35) or Vienna (48.21, 16.37). The single capital point is a proxy for countrywide conditions. The DAY2 archive represents forecasts at fixed lead times; the supplied dataset lacks individual forecast dissemination timestamps. The code applies each area's local time zone. Use the overlap of the printed date lists for cross-zone aggregation when they differ. [Energy-Charts API](https://api.energy-charts.info/) · [Open-Meteo previous runs](https://open-meteo.com/en/docs/previous-runs-api)

```sh
python research/methods/replay_foreign_battery.py --cz-workbooks ote_2025.xlsx ote_2026.xlsx --weather prague-weather.json
python research/methods/replay_foreign_battery.py --price be-price.json --weather brussels-weather.json --zone Europe/Brussels
python research/methods/replay_foreign_battery.py --price at-price.json --weather vienna-weather.json --zone Europe/Vienna
```

The optional `--dates` argument restricts foreign reporting to a comma-separated date intersection while leaving model training unchanged.


### Source receipt

Downloaded 28 November 2026. The Energy-Charts API identifies bidding zone AT as Austria and BE as Belgium, with both series supplied by Bundesnetzagentur via SMARD.de under CC BY 4.0. Each returned 40,420 consecutive 900-second observations in EUR/MWh covering local 00:00 on 1 October 2025 through 23:45 on 25 November 2026. Each DWD ICON Global weather response contained 10,104 consecutive UTC hourly timestamps, covering 02:00 on the first local day through 00:00 following the last. The returned grid points were 48.25° N, 16.375° E and 50.875° N, 4.375° E respectively. [Energy-Charts API specification](https://api.energy-charts.info/openapi.json) · [Price data license](https://creativecommons.org/licenses/by/4.0/)

| Exact request | SHA-256 of response |
|---|---|
| [AT price](https://api.energy-charts.info/price?bzn=AT&start=2025-10-01&end=2026-11-25) | `0ed1c862347a8353ac44d3617ae282a8154d777c053405117280a6bdcc3f683c` |
| [AT weather](https://previous-runs-api.open-meteo.com/v1/forecast?latitude=48.21&longitude=16.37&start_date=2025-10-01&end_date=2026-11-25&hourly=temperature_2m_previous_day2,wind_speed_10m_previous_day2,shortwave_radiation_previous_day2&models=icon_global&timeformat=unixtime) | `9c32098ea0212c77f4bbd015a1f119281e514036a7532a6b87270daafe559fba` |
| [BE price](https://api.energy-charts.info/price?bzn=BE&start=2025-10-01&end=2026-11-25) | `443b5df76b7fc8280549301c13cf72687c68390f957cd3a692b45a97b35df7ee` |
| [BE weather](https://previous-runs-api.open-meteo.com/v1/forecast?latitude=50.85&longitude=4.35&start_date=2025-10-01&end_date=2026-11-25&hourly=temperature_2m_previous_day2,wind_speed_10m_previous_day2,shortwave_radiation_previous_day2&models=icon_global&timeformat=unixtime) | `df504dace879d5cdfabe5f4951a2e9319e3c93ed88302318a1984dbb0b53be96` |

The weather byte hashes include a request-specific generation-time field. A later request can return identical weather values with a different byte hash.
