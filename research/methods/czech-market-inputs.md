# Did yesterday’s auction quantities, the German price or a Prague weather forecast improve the trade?

Adding the previous delivery day’s German–Czech auction price difference or Czech auction quantities to a price-only ridge regression reduced its net score in every period at both assumed costs. The new January–July replay favored the simpler four-week slot mean. All five rules lost money over those seven months when charged €10/MWh. [Replay](replay_market_inputs.py) · [[czech-spread-model-comparison]]

## Prior auction results

Each cell shows **net euros at €2 / €10 per traded MWh**, rounded. The €10 stress charges the original trades at a higher cost. Each forecast above +€2/MWh buys 1 MWh, each below −€2 sells 1 MWh. The benchmark assumes full auction acceptance and subsequent marking at OTE’s standard-contract weighted intraday price. A real order would require its own fill and exit assumptions.

| Inputs or rule | Jan–Jul 2026 | Aug–Oct 2026 | Nov 2–25, 2026 |
|---|---:|---:|---:|
| Four-week slot mean | 57,870 / −63,018 | 43,576 / −14,240 | −1,262 / −17,038 |
| Price-only ridge | 42,638 / −72,242 | 38,866 / −13,822 | 1,837 / −11,979 |
| Ridge + German–Czech price difference | 41,039 / −74,289 | 36,879 / −15,361 | 695 / −13,265 |
| Ridge + Czech volume and net exports | 41,651 / −76,557 | 37,056 / −15,912 | 1,760 / −12,160 |
| Ridge + both sets of inputs | 41,868 / −76,660 | 35,902 / −16,938 | 1,028 / −12,876 |

For delivery day D, add the same local quarter’s D−1 DE-LU clearing price minus its Czech clearing price in €/MWh, OTE DAM column E (total volume in MWh) and column H (net exports in MWh, exports minus imports). The coupled day-ahead auction for D−1 normally published these outcomes on D−2. This schedule leaves roughly one day before the D−1 noon decision. The downloaded price and volume series are retrospective, with no per-observation publication or revision history. These quantities measure prior cleared market activity. Their weak incremental scores leave open whether *new* transmission or generation forecasts would improve the bid. [Energy-Charts API](https://api.energy-charts.info/) · [OTE day-ahead results](https://www.ote-cr.cz/en/short-term-markets/electricity/day-ahead-market) · [[market-watchlist]]

The price-only inputs and full scoring assumptions follow [[czech-spread-model-comparison]]. Standardize on training rows and fit Ridge with penalty 10 on all eligible delivery dates through month start minus two days. Update the lagged inputs daily. Use the exact same quarters for every comparison within each table. January–July (208 days, 19,968 quarters) was newly scored. August–October (89 days, 8,544 quarters) and November (24 days, 2,304 quarters) had previously been scored for price-only models. The feature groups and comparisons were chosen before inspecting their scores. Results cover one country and one delivery year.

## Reproduce the auction-input replay

Download the English workbooks from the [OTE 2025 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) and [OTE 2026 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip). The German prices come from Bundesnetzagentur (SMARD.de), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), retrieved via Fraunhofer ISE Energy-Charts on 28 November 2026. The German JSON returned 40,420 time stamps and its SHA-256 begins with `76b77ff52a4f1514`. Convert UTC timestamps to Prague local time before joining quarters. The existing baseline removes clock-change delivery dates and rows with missing lagged prices.

```bash
curl -fsSL 'https://api.energy-charts.info/price?bzn=DE-LU&start=2025-10-01&end=2026-11-25' -o de-lu.json
python3 research/methods/replay_market_inputs.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx de-lu.json
```

## Did an archived weather forecast help?

Prague weather reduced the matched ridge score by €14,684 in January–July and improved it by €775 in August–October and €1,763 in November at €2/MWh. During January–July it traded 15,450 MWh against ridge’s 14,117 MWh. This single-site weather forecast gave little reason to increase trading activity over the longer window. It represents one location and one forecast lead. It leaves open the value of capacity-weighted national forecasts or revisions between model runs.

| Model on quarters with complete weather | Jan–Jul net €2 / €10 | Aug–Oct net €2 / €10 | Nov 2–25 net €2 / €10 |
|---|---:|---:|---:|
| Four-week slot mean | 58,520 / −60,488 | 43,576 / −14,240 | −1,262 / −17,038 |
| Matched price-only ridge | 41,468 / −71,468 | 38,326 / −14,314 | 1,766 / −12,050 |
| Ridge + three Prague forecasts | 26,784 / −96,816 | 39,101 / −13,203 | 3,529 / −11,071 |

The separate weather comparison was specified before looking at weather-arm scores. Request DWD ICON Global forecasts at 50.08° N, 14.44° E. The API returns a grid point at 50.125° N, 14.5° E. Use the 48-hour lead for 2 m temperature (°C), 10 m wind speed (km/h) and shortwave radiation (W/m²). For every quarter in an hour, use the forecasts labelled at the start of that hour. The radiation figure is the forecast mean over the preceding hour. For a 23:00 delivery-hour label, the forecast origin is about 23:00 on D−2, giving about 13 hours for dissemination before the assumed D−1 noon gate. The archive documents nominal forecast lead. We lack observed ingestion times or contemporaneous outage logs. [Open-Meteo Previous Runs documentation](https://open-meteo.com/en/docs/previous-runs-api)

The weather JSON has SHA-256 prefix `55321ff5b63797d7`. The API returned 77 missing hourly radiation values. Dropping quarters with any missing forecast left 19,660 January–July quarters on 206 days, and all original August–November scoring quarters. Models in this table also drop incomplete *training* rows, so the paired ridge scores differ slightly from the first table even when every scoring quarter is present. To reproduce from the same workbooks, pass the weather JSON as the final argument. [Companion replay](replay_market_inputs.py)

```bash
curl -fsSL 'https://previous-runs-api.open-meteo.com/v1/forecast?latitude=50.08&longitude=14.44&start_date=2025-10-01&end_date=2026-11-25&hourly=temperature_2m_previous_day2,wind_speed_10m_previous_day2,shortwave_radiation_previous_day2&models=icon_global&timeformat=unixtime' -o prague-weather.json
python3 research/methods/replay_market_inputs.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx de-lu.json prague-weather.json
```
