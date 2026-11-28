# Does the same Czech auction bid earn the same amount under different intraday marks?

**Changing only the mark turned a €55,280 gain into a €12,114 loss.** On the matched January–July quarters, the continuous-history four-week rule traded the same 13,788 MWh in all three scenarios. At €2/MWh cost it earned €55,280 at the continuous price, lost €12,114 at IDA1 and earned €11,906 at IDA2. The sign of the buyer’s spread actually reversed between continuous and IDA1 in 37.3% of quarters. Learning the four-week mean from IDA2 itself improved its net at €2 in each window, although all three IDA2 results turned negative at €10.

**The same 13,788 MWh of January–July positions earned €55,280 against the continuous mark, lost €12,114 against IDA1 and earned €11,906 against IDA2 at €2/MWh.** The IDA2 rule trained on its own settlement history beat the continuous-trained four-week rule in each of the three windows. The all-day comparison below holds quarters and costs constant.

An auction buyer earns the later mark minus its day-ahead purchase price. OTE publishes several plausible later prices for a given quarter. Its continuous-market weighted price aggregates standard-contract trading, while each intraday auction (IDA) has its own Czech marginal price. All occur after the pre-noon D−1 bid gate assumed here. OTE schedules IDA1 at 15:00 and IDA2 at 22:00 on D−1 for the whole delivery day. IDA3 closes at 10:00 on D for noon to midnight. Distinguish those sessions explicitly when the organizers name a benchmark. [OTE June 2024 technical webinar, section 4.2](https://www.ote-cr.cz/en/documentation/electricity-documentation/20240618_eng_webinar-ote-18-6-2024.pdf) · [OTE market parameters](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets)

## What was compared?

One scenario keeps the original continuous-mark signals and changes only the settlement mark. The other constructs the same signals from the history of the actual target spread. For each quarter, the weekly signal is its spread seven calendar days earlier. The four-week mean uses D−29 through D−2 with at least 20 observations. Those cutoffs apply to every mark, including earlier-clearing auctions. Buy 1 MWh above +€2/MWh, sell 1 MWh below −€2/MWh and otherwise sit out. Flat earns €0 in every cell. The €10 cost is applied to the same positions as the €2 cost. The comparison was specified before these scores were inspected. [Script](replay_settlement_marks.py) · [[czech-spread-model-comparison]]

Two matched panels address different questions. The all-day panel requires valid continuous, IDA1 and IDA2 marks and both rules’ lag inputs for each, on the original baseline’s eligible dates and quarters. The afternoon panel adds the same requirements for IDA3. Every policy and mark within each panel uses exactly the same rows. Across panels the available quarters differ. Published IDA prices on zero-volume quarters were omitted both as outcomes and from the historical signals. The positive-volume restriction uses information revealed after the bid gate and conditions the comparison on observed auction activity. These conditional results cannot establish earnings across all submitted orders. Even positive aggregate volume does not prove a 1 MWh order could clear.

## All-day comparison

Scored quarters and distinct delivery days in chronological window order were 18,236 (190 days), 6,240 (65 days), 2,304 (24 days). Each score pair gives **net euros at €2 / €10 per traded MWh**. IM denotes the continuous-market weighted mark.

| Settlement | Signal history | Rule | Jan–Jul | Aug–Oct | Nov 2–25 |
|---|---|---|---:|---:|---:|
| IM | IM | Four-week mean | 55,280 / −55,024 | 35,958 / −6,530 | −1,262 / −17,038 |
| IM | IM | Weekly | 932 / −126,492 | 8,557 / −37,139 | 17,437 / 149 |
| IDA1 | IM | Four-week mean | −12,114 / −122,418 | 3,884 / −38,604 | 12 / −15,764 |
| IDA1 | IM | Weekly | −18,739 / −146,163 | −3,502 / −49,198 | −56 / −17,344 |
| IDA1 | IDA1 | Four-week mean | −1,894 / −56,030 | 3,474 / −24,654 | −2,585 / −14,865 |
| IDA1 | IDA1 | Weekly | −11,244 / −105,212 | −3,335 / −41,023 | −1,640 / −16,800 |
| IDA2 | IM | Four-week mean | 11,906 / −98,398 | 5,217 / −37,271 | 321 / −15,455 |
| IDA2 | IM | Weekly | −22,902 / −150,326 | 2,299 / −43,397 | 4,885 / −12,403 |
| IDA2 | IDA2 | Four-week mean | 17,462 / −76,930 | 13,089 / −24,623 | 1,023 / −15,329 |
| IDA2 | IDA2 | Weekly | −6,015 / −123,055 | 666 / −42,990 | 1,358 / −15,194 |

Against IM, each cell below gives Pearson correlation of **mark prices / buyer spreads**, followed by the percentages of all matched quarters with **strictly opposite spread signs / at least one exactly zero spread**.

| Mark | Jan–Jul | Aug–Oct | Nov 2–25 |
|---|---:|---:|---:|
| IDA1 | 0.917 / 0.253 / 37.3 / 4.5 | 0.926 / 0.296 / 36.1 / 2.3 | 0.936 / 0.371 / 36.0 / 1.5 |
| IDA2 | 0.934 / 0.499 / 31.0 / 0.5 | 0.934 / 0.508 / 28.8 / 0.4 | 0.946 / 0.546 / 26.9 / 0.4 |

## Afternoon comparison

Scored quarters and distinct delivery days in chronological window order were 8,932 (187 days), 3,118 (65 days), 1,150 (24 days). Each score pair gives **net euros at €2 / €10 per traded MWh**. IM denotes the continuous-market weighted mark.

| Settlement | Signal history | Rule | Jan–Jul | Aug–Oct | Nov 2–25 |
|---|---|---|---:|---:|---:|
| IM | IM | Four-week mean | 31,210 / −28,806 | 22,778 / 642 | −1,908 / −9,844 |
| IM | IM | Weekly | 4,070 / −59,250 | 6,204 / −16,652 | 8,845 / 93 |
| IDA3 | IM | Four-week mean | 3,045 / −56,971 | 6,854 / −15,282 | −3,887 / −11,823 |
| IDA3 | IM | Weekly | −12,317 / −75,637 | 454 / −22,402 | 3,676 / −5,076 |
| IDA3 | IDA3 | Four-week mean | 1,824 / −46,728 | 6,354 / −12,926 | −2,910 / −10,454 |
| IDA3 | IDA3 | Weekly | −6,342 / −68,046 | −3,129 / −26,001 | 2,664 / −5,856 |

Against IM, each cell below gives Pearson correlation of **mark prices / buyer spreads**, followed by the percentages of all matched quarters with **strictly opposite spread signs / at least one exactly zero spread**.

| Mark | Jan–Jul | Aug–Oct | Nov 2–25 |
|---|---:|---:|---:|
| IDA1 | 0.918 / 0.258 / 36.8 / 5.0 | 0.93 / 0.243 / 38.0 / 2.5 | 0.939 / 0.359 / 32.5 / 1.4 |
| IDA2 | 0.935 / 0.493 / 32.8 / 0.5 | 0.935 / 0.424 / 35.1 / 0.4 | 0.94 / 0.468 / 29.3 / 0.3 |
| IDA3 | 0.954 / 0.693 / 25.1 / 0.2 | 0.954 / 0.654 / 24.8 / 0.2 | 0.961 / 0.681 / 18.8 / 0.3 |

## Reproduce

Download the two English V0 markets/RRD workbooks and extract them from the ZIPs. On “IDA CZ”, the quarter-hour EUR/MWh prices for IDA1, IDA2 and IDA3 are columns J, S and AB. Their corresponding cleared volumes including imports and exports are I, R and AA. The day-ahead price is DAM column D and the continuous mark is IM (EUR) column J. The 2026 workbook can change as OTE updates it. The workbook SHA-256 prefixes and Python environment appear in [[czech-spread-model-comparison]]. We downloaded retrospective results and could not reconstruct publication delays or revisions. The replay also prints turnover for every strategy and the full afternoon IDA1 and IDA2 results. [2025 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)

```bash
python3 research/methods/replay_settlement_marks.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx
```
