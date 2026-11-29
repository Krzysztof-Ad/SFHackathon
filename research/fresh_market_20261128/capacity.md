# Demand, calendar and announced thermal capacity

Forecast load and thermal availability improved day-ahead price estimates materially across three chronological windows. Their strongest tested use is pricing the expected entry. The same features reduced the payoff of a simple spread-based side rule. Ramps and large nuclear outages had informative historical contrasts, but neither improved the renewable/calendar rule reliably.

## Forward evaluation

The discovery sample contains 474 complete UTC delivery dates from 2023-01-01 through 2024-04-18. The subsequent 256 complete dates and one partial date were withheld. Three expanding-window validation blocks covered 90, 90 and 114 days from 2023-06-30 onward. Each training window ended at D−2 relative to its first validation day, so all training labels were available before the D−1 noon gate. All 11,376 discovery outcomes satisfy the spread identity exactly.

Fixed shallow histogram gradient-boosting models used separate targets for day-ahead price, settlement price and spread. Payoff is for a one-MWh position in the direction of the spread prediction every hour, valued at the historical zero-team spread and assuming each position fills. The paired 95% intervals resample UTC calendar weeks. They are descriptive under regime change and multiple exploratory comparisons.

| Features added to preceding row unless marked | DA MAE | Settlement MAE | Spread MAE | Payoff | Three forward payoffs | Change from renewables, 95% interval |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| UTC calendar | 29.37 | 48.41 | 37.49 | 5.30 | 5.30 / 2.41 / 7.58 | −5.66 to −1.90 |
| Wind and solar forecasts | 22.10 | 41.37 | 36.83 | 8.99 | 8.77 / 8.24 / 9.75 | Reference |
| Load level, disagreement and net load | 18.74 | 40.21 | 36.72 | 7.78 | 8.41 / 6.99 / 7.90 | −2.35 to −0.01 |
| Announced thermal capacity and headroom | 17.38 | 39.31 | 37.63 | 6.27 | 5.22 / 5.20 / 7.94 | −4.87 to −0.33 |
| Nuclear, gas, hard-coal and lignite outages | 17.14 | 38.59 | 37.30 | 7.04 | 5.27 / 6.64 / 8.77 | −4.28 to +0.39 |
| Load, net-load and capacity ramps and winter evening flag | 17.09 | 38.59 | 36.94 | 7.90 | 5.86 / 8.23 / 9.24 | −3.19 to +0.98 |
| Renewables plus load ramp only | 22.28 | 40.93 | 36.69 | 8.28 | 8.48 / 7.48 / 8.76 | −1.45 to +0.03 |
| Renewables plus net-load ramp only | 21.97 | 41.21 | 36.83 | 8.54 | 8.51 / 7.80 / 9.15 | −1.17 to +0.34 |
| Renewables plus nuclear outage MW only | 21.23 | 40.72 | 37.02 | 8.91 | 7.00 / 9.19 / 10.20 | −1.57 to +1.55 |

All values are EUR/MWh. DA MAE for renewables alone was 13.88 / 25.06 / 26.25 by window. With load and aggregate thermal capacity it fell to 10.89 / 15.52 / 23.98. Fuel breakdown helped the first two windows and raised DA MAE to 24.71 in the third. The mean spread was −8.15 in 2023 Q2, +4.25 in Q3 and −1.55 in 2024 Q1.

## Spread contrasts and price level

Thresholds are 20th and 80th percentiles from the first 180 dates. The observations below are from the three forward blocks. Day-ahead price bands are diagnostic because they require the auction outcome, which is unavailable at the gate. Conditioning on it can introduce selection.

- **Load and calendar.** Inflexible load at or above 22.37 GW (1,077 hours) had mean DA price €138.99 and spread +€1.04. At or below 14.69 GW (1,662 hours), means were €80.39 and −€3.02. Weekends averaged DA €86.32 and spread +€1.98 versus €118.18 and −€0.38 on weekdays. November–February at 15:00–20:00 UTC averaged DA €146.95 and spread +€1.59, compared with €104.73 and +€0.14 otherwise. The winter evening spread averaged −€0.12 when DA exceeded €120.
- **Headroom and scarcity.** Announced thermal MW minus forecast net load is a proxy for headroom, where net load subtracts wind and solar from inflexible demand. Headroom at or below 15.64 GW had DA €159.24 and spread +€8.53 (1,023 hours), versus €68.40 and −€5.34 at or above 22.31 GW (1,865 hours). All but one low-headroom observation had DA above €120. No high-headroom observation was in that band. High net load was similarly concentrated in the expensive band. The proxy includes capacity across costs and omits flexible demand, dispatch economics and ramp constraints.
- **Ramps.** Load changes above +626 MW/h and below −662 MW/h had nearly identical mean DA prices (€115.81 and €116.26) and spreads of +€6.91 and −€5.32. In the €80–120 DA band the spreads were +€5.62 and −€3.40. Above €120 they were +€10.54 and −€6.95. The up-minus-down spread contrast after removing the calendar/renewable forecast was +€2.71 / −€1.86 / +€5.94 by window. In low headroom, rising load averaged +€16.78 spread and +€4.31 model residual (225 hours), compared with −€0.40 spread and −€5.63 residual for falling load (200 hours). In other headroom the corresponding residuals were +€0.26 and −€1.09. Overriding the renewable/calendar side when ramps were extreme and its absolute forecast was within €5 or €10 reduced mean payoff slightly.
- **Nuclear.** Announced nuclear loss of at least 1,595 MW (1,525 hours) averaged DA €111.29 and spread +€10.85, versus DA €106.71 and spread −€1.53 with zero announced loss (4,543 hours). Intermediate losses averaged spread −€7.63 (988 hours). Large-loss spreads were +€7.16 / +€21.47 / +€8.90 by window. They were +€2.63 / +€12.88 / +€9.86 in the €40–80, €80–120 and above-€120 price bands. The large-versus-zero residual difference was −€0.56 / +€24.38 / +€8.55 by window. For baseline signals within €5 of zero, a long override at high losses and a short override at zero loss changed 634 hours and added €0.44/MWh overall (weekly interval −€0.65 to +€1.60).
- **Gas, coal and lignite.** Large gas outages (at least 755 MW) had spread −€0.29 against +€1.37 with zero gas outages. Large hard-coal outages (at least 680 MW) averaged −€4.11 against +€1.58. The large hard-coal group's residual was negative in each forward window, at −€6.99 / −€18.96 / −€4.69. Large lignite outages (at least 960 MW) averaged +€4.14 versus +€2.51 with zero lignite outages, but the difference was negative in the final window. These grouped associations do not establish marginal effects of fuel-specific availability.

## What is available at the gate

The brief supplies hourly provider forecasts for inflexible load, wind and solar, and aggregate announced thermal capacity. The models use available-provider means. Calendar and within-day ramps require no detailed requests. The midnight ramp is missing because the chosen feature uses the current brief only.

For fuel breakdown, keep notice versions published at or before the gate and select the highest version per event before filtering by effective interval. At each quarter-hour start, use the maximum unavailable MW per unit among active events and sum across units. Some units carry simultaneous notices. Reconstructing the total this way implies 33,925 MW gross thermal capacity in every discovery hour when added to the aggregate gate outlook. Unit prefixes NUC, CCG and OCG, COA, and LIG identify nuclear, gas, hard coal and lignite. These grouped features measure outage MW. Gross available capacity by fuel has no verified denominator in these files. The aggregate works without a feed request when time is short. [Official data reference](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md)

Load and announced capacity are candidates for the day-ahead entry-price model. A limit-price rule still requires later-date evaluation with price-dependent fills and auction impact. No discovery result establishes a live direction benefit.

Source data are the original monthly prices_hourly, outlook_15m and thermal_notices partitions. Run `.venv/bin/python research/fresh_market_20261128/capacity.py`. An optional argument selects a different extracted history directory. [Analysis script](capacity.py)
