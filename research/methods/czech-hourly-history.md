# Did the spread rules travel to earlier Czech delivery years?

**The four-week mean made €82,807 in 2022, then lost €1,834 across the next 986 eligible days combined.** At the same €2/MWh cost, the matched-pair portfolio earned €195 in 2023 and €1,548 in 2024, with losses in both other periods. The higher margin on selective matched pairs in the later quarter-hour auction has little support in these earlier hourly auctions. The selective rule did have the smallest worst daily loss of the four rules in every period. Its much smaller traded volume also limits losses. [Hourly replay](replay_hourly_history.py) · [[czech-adaptive-strategies]]

## Cash and risk

One 1 MW order for an hour exposes 1 MWh. Gross cash assumes every selected order fills at the Czech auction price and settles automatically at the continuous intraday delivery-hour index. Net cash deducts the indicated total cost per MWh of position. Both cost columns use identical orders. Drawdown is the largest fall from a running daily-close peak, starting each year at zero, at €2/MWh cost. Results are euros rounded to the nearest whole euro. [Replay](replay_hourly_history.py)

| Year (eligible days) | Rule | Traded MWh | Gross € | Net at €2/MWh | Net at €10/MWh | Drawdown € | Worst day € |
|---|---|---:|---:|---:|---:|---:|---:|
| 2022 (338) | Mean | 6,958 | 96,723 | 82,807 | 27,143 | 4,732 | −1,659 |
| 2022 (338) | Median | 7,002 | 95,685 | 81,681 | 25,665 | 3,730 | −1,659 |
| 2022 (338) | Weekly | 7,638 | 22,646 | 7,370 | −53,734 | 9,436 | −2,233 |
| 2022 (338) | Pairs | 988 | 722 | −1,254 | −9,158 | 1,589 | −539 |
| 2023 (359) | Mean | 5,016 | 2,139 | −7,893 | −48,020 | 8,051 | −739 |
| 2023 (359) | Median | 4,784 | 2,185 | −7,383 | −45,655 | 7,441 | −610 |
| 2023 (359) | Weekly | 7,444 | −1,030 | −15,918 | −75,470 | 16,116 | −1,247 |
| 2023 (359) | Pairs | 1,520 | 3,235 | 195 | −11,965 | 1,182 | −171 |
| 2024 (358) | Mean | 5,748 | 21,325 | 9,829 | −36,155 | 5,522 | −895 |
| 2024 (358) | Median | 4,823 | 8,119 | −1,527 | −40,111 | 8,999 | −877 |
| 2024 (358) | Weekly | 7,461 | 9,750 | −5,172 | −64,860 | 9,145 | −995 |
| 2024 (358) | Pairs | 1,342 | 4,232 | 1,548 | −9,188 | 2,137 | −487 |
| 2025 (269) | Mean | 4,771 | 5,772 | −3,770 | −41,938 | 5,135 | −2,742 |
| 2025 (269) | Median | 4,079 | 7,966 | −192 | −32,824 | 3,944 | −2,470 |
| 2025 (269) | Weekly | 5,558 | 985 | −10,131 | −54,595 | 10,880 | −2,676 |
| 2025 (269) | Pairs | 874 | 127 | −1,621 | −8,613 | 2,751 | −386 |

The weekly rule lost money after the €2 charge in three of four periods. The paired rule lost money in every period at €10. Only the unrestricted mean and median in 2022 earned enough gross cash to absorb that charge. OTE describes the 2022 energy crisis as a period of extremely high traded prices. These annual comparisons show sensitivity to the period, while the change in product mix also limits comparisons across years. [OTE 2025 retrospective](https://www.ote-cr.cz/en/about-ote/ote-news/Press%20Release_20260130_the%20Year%20of%202025%20in%20numbers_Trade%20volumes.pdf)

## Protocol and delivery-hour benchmark

The rules and report columns were specified before scoring the hourly data. The unrestricted rules buy on a predicted spread above €2/MWh and sell below −€2/MWh. Forecast the same hour using either the mean or median from D−29 through D−2, requiring at least 20 observed dates, or the observation from D−7. The paired rule ranks the mean forecasts and takes equal counts of the strongest eligible buys and sells, up to three on each side. Break ties by earlier delivery hour. Three hourly positions cover the same duration on each side as 12 quarter-hour positions. Here the maximum paired daily volume is 6 MWh at 1 MW. The earlier quarter-hour replay used 1 MWh per quarter, so direct comparison of cash totals would also change the position size in MW. [Quarter-hour specification](czech-adaptive-strategies.md)

All four policies share the same evaluation days. Exclude Prague clock-change days, preserve gaps in the calendar for date lags, and require marks and all three forecasts for every hour of the scored day. A week after a missing day, the weekly rule also lacks a forecast. The first eligible date was 22 January 2022 and the last was 30 September 2025. These retrospective V0 workbooks have a D−3 publication convention. The replay assumes prior completed trading-day prices were observable by the decision from market results. The annual files alone cannot establish exact historical arrival or revision times. [OTE yearly report definitions](https://www.ote-cr.cz/en/statistics/yearly-market-report)

- In 2022–23, take DAM column I and IM (EUR) column G, the explicitly labeled hourly-contract VWAP, using its column D volume. In 2024 use those same columns, whose IM labels now say standard contracts. The 2024 IM sheet retains the heading “Hour” after 1 July while its period count rises to 96 on ordinary days. Day-ahead stays hourly. [2022 workbook ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2022/Annual_market_report_2022_V0.zip) · [2023 workbook ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2023/Annual_market_report_2023_V0.zip) · [2024 workbook ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2024/Annual_market_report_2024_V0.zip)
- From July 2024 through September 2025, group the four delivery quarters in each local hour. Calculate the sum of standard VWAP × standard MWh divided by total standard MWh. Skip an hour with zero total volume or missing prices for reported positive volume. For 2025 use DAM column D, IM column J and IM volume column H. As a check on interpretation, for 00:00–01:00 on 1 January 2025, the four component volumes totaled 266.575 MWh and gave €142.827/MWh. OTE’s own hourly summary shows €142.826/MWh, consistent with rounding of constituent prices. The calculation counts the resulting hourly spread once. [2025 workbook ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip)
- Before July 2024, the benchmark equals the native hourly standard-contract VWAP. Later, both hourly and quarter-hour contracts traded in the continuous market. The mixed-period mark describes the price per traded standard MWh delivered in the hour. An actual flat hourly position closed separately in all four quarters could earn a different price. The auction itself first cleared quarter-hours for 1 October 2025 delivery. [OTE product parameters](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets) · [OTE day-ahead transition](https://www.ote-cr.cz/en/about-ote/ote-news/successful-implementation-of-the-15-minute-trading-interval-on-the-day-ahead-market)

## Reproduce

Extract the four linked V0 files. With pandas, openpyxl and xlrd installed, run:

```sh
python3 research/methods/replay_hourly_history.py Annual_market_report_2022_V0.xls Annual_market_report_2023_V0.xls Annual_market_report_2024_V0.xlsx Annual_report_2025_V0_markets_RRD.xlsx
```

ZIP SHA-256 prefixes, in year order, were `d1179b900d99`, `857b2484ca98`, `e027a90ab9e9` and `66eb29441cbd`. Downloaded 28 November 2026.
