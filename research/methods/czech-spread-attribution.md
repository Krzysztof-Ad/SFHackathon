# What part of the Czech auction-to-intraday replay required quarter-hour timing?

The four-week forecasts captured mostly **within-hour spread differences**. For the four-week mean, these differences earned €78,641 of €88,092 gross in January–July (89%) and €39,216 of €58,030 in August–October (68%). Moving its orders among quarters at fixed exposure to every hour cut January–July simulated net cash from **€57,870 to −€20,771** at €2/MWh. November's winning weekly rule was different. Most of its gross came from its daily long or short exposure coinciding with the realized daily spread. [Cash attribution and rotations](replay_spread_attribution.py)

## The same hour, different quarter

All cash is in euros, on orders with the €2/MWh entry hurdle and the €2/MWh cost. The three gross terms add to actual gross. “Timing averaged” is net cash averaged over the observed positions and their three rotations. Each rotation keeps hourly signed energy and turnover exactly fixed.

| Delivery window | Rule | MWh | Day level | Hour vs day | Quarter vs hour | Actual net | Timing averaged |
|---|---|---:|---:|---:|---:|---:|---:|
| Jan–Jul (208 days) | Four-week mean | 15,111 | 9,297 | 154 | 78,641 | 57,870 | −20,771 |
| | Four-week median | 14,240 | 12,036 | −302 | 78,724 | 61,978 | −16,745 |
| | Last week | 17,440 | −5,760 | −1,204 | 44,910 | 3,066 | −41,844 |
| | Daily-neutral mean | 4,850 | 0 | −4 | 53,540 | 43,836 | −9,704 |
| | Hour-neutral mean | 5,800 | 0 | 0 | 62,326 | 50,726 | −11,600 |
| Aug–Oct (89 days) | Four-week mean | 7,227 | 3,247 | 15,568 | 39,216 | 43,576 | 4,361 |
| | Four-week median | 6,772 | 1,335 | 12,454 | 40,091 | 40,336 | 245 |
| | Last week | 7,824 | −5,094 | 5,275 | 19,524 | 4,057 | −15,467 |
| | Daily-neutral mean | 2,136 | 0 | 4,556 | 25,307 | 25,592 | 284 |
| | Hour-neutral mean | 2,544 | 0 | 0 | 31,767 | 26,679 | −5,088 |
| Nov 2–25 (24 days) | Four-week mean | 1,972 | −1,207 | −1,642 | 5,531 | −1,262 | −6,793 |
| | Four-week median | 1,912 | 860 | −210 | 5,742 | 2,568 | −3,174 |
| | Last week | 2,161 | 16,017 | 3,197 | 2,545 | 17,437 | 14,892 |
| | Daily-neutral mean | 542 | 0 | −462 | 4,215 | 2,669 | −1,546 |
| | Hour-neutral mean | 434 | 0 | 0 | 4,312 | 3,444 | −868 |

The quarter term for the four-week mean averaged **€378/day** (seven-day-block 95% interval €329–€418) in January–July, **€441/day** (€413–€488) in August–October and **€230/day** (€175–€269) on 2–25 November. The hour-neutral rule's corresponding ranges were €259–€331, €331–€397 and €131–€198. The individual January–July rotations of the mean had *gross* cash of −€5,702, −€43,898 and −€688 at one, two and three slots respectively versus €88,092 for actual. The rotation outputs complement the exact accounting identity and have no causal or randomization-test interpretation. [Cash attribution and rotations](replay_spread_attribution.py)

The daily-neutral rule removed daily level exposure. The hour-neutral rule also removed exposure to which hours had higher spreads, at the cost of requiring both a buy and sell in the same hour. At the €2 hurdle, the hour-neutral rule used more volume than daily-neutral in both earlier windows. Its net per MWh was €8.75, €10.49 and €7.94 versus €9.04, €11.98 and €4.93 for daily-neutral. These are different portfolios with full fills assumed for both legs.

## Costs and seasons

| Rule | Jan–Jul | Aug–Oct | Nov 2–25 | Jan–Jul | Aug–Oct | Nov 2–25 |
|---|---:|---:|---:|---:|---:|---:|
| | **€2 hurdle, €10 cost** | | | **€10 hurdle and cost** | | |
| Four-week mean | −63,018 | −14,240 | −17,038 | 3,824 | 6,766 | −4,123 |
| Four-week median | −51,942 | −13,840 | −12,728 | 9,879 | 6,163 | −3,535 |
| Last week | −136,454 | −58,535 | 149 | −68,465 | −38,564 | 2,882 |
| Daily-neutral mean | 5,036 | 8,504 | −1,667 | 7,232 | 7,625 | −636 |
| Hour-neutral mean | 4,326 | 6,327 | −28 | 9,348 | 6,681 | 149 |

At the €10 hurdle, quarter timing contributed €46,143, €28,025 and €3,853 gross for the four-week mean. The season breakdown shows quarter dominance beyond the full windows. January–February was the weakest period for the hour-neutral rule under an equal €10 hurdle and cost. Complete seasonal decompositions for all rules are in the script output.

| Delivery period | Mean gross day | Mean gross hour | Mean gross quarter | Hour-neutral net, €2 hurdle and cost | Hour-neutral net, €10 hurdle and cost |
|---|---:|---:|---:|---:|---:|
| Jan–Feb (59 days) | 4,551 | 1,067 | 13,449 | 7,549 | −125 |
| Mar–May (88 days) | 4,501 | −477 | 40,710 | 27,285 | 6,549 |
| Jun–Jul (61 days) | 245 | −435 | 24,483 | 15,892 | 2,925 |
| Aug (31 days) | −601 | 7,426 | 12,110 | 8,046 | 2,094 |
| Sep–Oct (58 days) | 3,848 | 8,141 | 27,106 | 18,634 | 4,587 |
| Nov 2–25 (24 days) | −1,207 | −1,642 | 5,531 | 3,444 | 149 |

## Protocol set before scoring · 28 November 2026

Reuse the eligibility mask, 2025–26 annual workbooks, calculation of the 28-calendar-day same-slot mean and median, and the existing daily-neutral portfolio from [[czech-adaptive-strategies]]. The assumed day-ahead gate is noon Prague time on D−1, with complete intraday marks through D−2 only. Use delivery windows 1 January–31 July, 1 August–31 October, and 2–25 November 2026 separately. Also report January–February, March–May, June–July, August and September–October, partial seasons where the main windows split a season. Use strict €2 and €10/MWh entry hurdles. Stress the €2 orders at an all-in cost of €10/MWh, as well as using matched hurdle and cost. Each accepted quarter has 1 MWh position size.

Compare unrestricted mean and median, the original daily-neutral mean portfolio (up to 12 longs and 12 shorts), and a rule that selects only one long and one short in an hour when the highest and lowest slot forecasts from the mean each clear their directional hurdle. Choose the earliest delivery time in a tie. Include the previous-week unrestricted rule because it led the November replay.

For each policy, assign its realized gross exactly to three terms. For realized spread S, daily average D, hour average H and signed position p, sum p×D, p×(H−D), and p×(S−H). Report each in euros. Charge costs separately on absolute MWh. Use complete 96-quarter days and 24 four-quarter clock hours. Equal signed MWh within a day cancels the daily component. Equal signed MWh within each hour cancels both coarser components.

Shift each hour’s four signed positions by one, two and three quarter slots cyclically. Each shift fixes volume, signed MWh per hour, and the position’s hour and day. Report cash for each rotation and the average of all four rotations, including the actual position. That four-rotation average is exactly the gross available at the same hour/day exposure with timing averaged out. The actual cash less this average is the quarter term. The actual less the mean of the three nonzero shifts equals four-thirds of the quarter term. Report the quarter term per day and its seven-day moving block interval on each main window using the original block resampler. The rotations are attribution controls and the intervals describe observed sampling variation. They were designed after the previous policy performance was known.

## Follow-up specified after the attribution, before scoring this forecast

Test whether anticipated day-ahead quarter-hour shape alone explains the within-hour signal. In every observed historical day, subtract the hourly mean from each of its four day-ahead prices. Forecast the spread with the negative of that deviation averaged for each same delivery slot over D−29 through D−2, requiring 20 observations. The model uses historical day-ahead prices only. Current realized day-ahead prices are unavailable at the bid decision. Compare this signal with the original mean-spread signal using the same hour-neutral policy and entry hurdles and costs of €2/€10 per traded MWh. Report quarterly cash separately as the negative signed day-ahead residual plus the signed intraday residual. As an ex-post diagnostic, report each market’s RMS within-hour residual, their ratio, and the slope of the observed intraday residual on the auction residual through zero. These comparisons characterize the observed index and prices. Timing of trades, the mix of contracts in the mark and market behavior can all affect them.

### An auction-only forecast captured the pattern

The realized OTE intraday mark was flatter within the hour. Its root mean square deviation from the hourly mean was **42% to 49% of the day-ahead deviation**, and each €1/MWh of day-ahead deviation was associated with about €0.31–€0.33/MWh in the same direction in the later mark. An hour-neutral rule using the trailing day-ahead shape alone made more total net cash than the spread-based rule in each window at matched hurdles and costs. It also traded considerably more. At the €10 hurdle and cost, January–July net per traded MWh was **€2.64** for the auction-only forecast and **€5.86** for the spread forecast. Repricing unchanged €2-hurdle orders at €10/MWh gives the auction-only forecast a worse total in all three periods.

| Delivery window | DA within-hour RMS €/MWh | IM within-hour RMS €/MWh | IM/DA RMS ratio | IM-on-DA slope |
|---|---:|---:|---:|---:|
| Jan–Jul | 15.16 | 6.37 | 0.420 | 0.321 |
| Aug–Oct | 17.11 | 7.53 | 0.440 | 0.314 |
| Nov 2–25 | 12.77 | 6.24 | 0.489 | 0.328 |

| Delivery window | Signal for hour-neutral pairs | MWh at €2 hurdle | Net at €2 | Same orders, net at €10 | MWh at €10 hurdle | Higher hurdle, net at €10 |
|---|---|---:|---:|---:|---:|---:|
| Jan–Jul | Four-week spread | 5,800 | 50,726 | 4,326 | 1,594 | 9,348 |
| | Auction shape alone | 8,692 | 60,384 | −9,152 | 4,564 | 12,071 |
| Aug–Oct | Four-week spread | 2,544 | 26,679 | 6,327 | 1,036 | 6,681 |
| | Auction shape alone | 3,912 | 31,489 | 193 | 2,330 | 8,379 |
| Nov 2–25 | Four-week spread | 434 | 3,444 | −28 | 82 | 149 |
| | Auction shape alone | 944 | 5,023 | −2,529 | 544 | 274 |

For the auction-only rule at the €2 hurdle, the negative of its signed day-ahead deviation contributed **+€116,867 / +€61,317 / +€10,838** gross in the three windows. Its signed intraday deviation contributed **−€39,099 / −€22,004 / −€3,927**. The second leg gave back part of the first in every period. The weight of the evidence is that repeatable day-ahead quarter differentials and their smaller equivalents in the retrospective OTE mark explain much of this replay. The averaging of hourly and quarter-hour contracts in the published mark could affect that relationship. The OTE documentation identifies those products in its mark, while the aggregate replay cannot identify how much their mixture contributed or a trader could capture in individual prints. Compare [[czech-trade-windows]] for a trade-tape window analysis. [OTE Public Web Services, GetImPricePeriodE](https://www.ote-cr.cz/en/documentation/xsd-wsdl-ote-public-web-services/user_manual_web_services_ote_en_g.pdf) · [OTE continuous intraday results](https://www.ote-cr.cz/en/short-term-markets/electricity/intra-day-market?set_language=en)

## Inputs and reproduction

- Auction is marginal Czech day-ahead in column D of **DAM**. Intraday is the weighted standard-contract price in column J of **IM (EUR)**. Use the first quarter-hour block. The study uses historical workbooks, full order acceptance and automatic settlement at the published mark. The day-ahead gate is noon D−1, and the historical data lack original publication timestamps. Day-ahead quarter-hour delivery began on 1 October 2025. [OTE 15-minute transition](https://webdav.ote-cr.cz/en/documentation/electricity-documentation/information-to-switch-to-15-min-interval) · [OTE market parameters](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets) · [2025 archive ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 archive ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)
- Input SHA-256 prefixes are `f8c9a6845473cf4a` and `a6d832b38a850726` for the extracted 2025 and 2026 files. The common sample has 19,968, 8,544 and 2,304 quarters. The observation mask omits 29–31 March, 5 April and 25–27 October for clock changes and missing lag features. The 2–25 November window starts after the excluded lag date, 1 November. The seven-day resampler uses 10,000 draws, seed 17, with no block crossing a date gap. [Original sample and environment](czech-spread-model-comparison.md)
- For each compared policy and both hurdles, the maximum daily gap between actual gross and the three accounting terms, and between average rotation cash and the two coarser terms, rounded to zero at nine decimal places. Signed daily volume was exactly zero for each neutral policy. The hour-neutral rules also had exactly zero signed volume within every hour. The unrestricted and daily-neutral policies reproduce their corresponding original net totals. [Reproduction script](replay_spread_attribution.py)

```sh
python3 research/methods/replay_spread_attribution.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx
```
