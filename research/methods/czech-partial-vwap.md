# Can a 09:55 Czech bid use the portion of its settlement VWAP already observed?

**The frozen 09:55 rule ranked first against all six active controls on both new sets of 16 dates.** Primary net was €93.68 against the strongest control’s €65.21. Replication was €117.42 against €115.27. The rule cleared the prespecified 25% advantage over the positive control median in the primary cohort (+534%). Its replication advantage was +14.94%, below the threshold. Both intervals for the paired advantage over the strongest control include zero. [Frozen rule and controls](https://github.com/Krzysztof-Ad/SFHackathon/commit/7dbc6c4) · [Replay](replay_partial_vwap.py)

## Held-out results

| Settlement and costs | Primary rule | Primary best / median control | Advantage over best / median | Replication rule | Replication best / median control | Advantage over best / median |
|---|---:|---:|---:|---:|---:|---:|
| Whole native VWAP, €2/MWh | €93.68 | €65.21 / €14.78 | +€28.47 / +€78.89 | €117.42 | €115.27 / €102.16 | +€2.15 / +€15.26 |
| Post-10:00 native VWAP, €2/MWh | €73.83 | €35.26 / −€16.76 | +€38.57 / +€90.59 | €73.84 | €75.60 / €62.96 | −€1.76 / +€10.88 |
| Whole native VWAP, €10/MWh | −€20.72 | −€41.10 / −€76.29 | +€20.38 / +€55.57 | €1.42 | €50.87 / −€5.60 | −€49.45 / +€7.02 |

The same frozen bids generate every row. The mandatory €2/MWh fee and identical comparator fee are included in the first two rows. The active controls also keep their own independently selected development widths. Flat earns €0. Primary and replication had pre-gate trades on 764/768 and 765/768 eligible quarters. Respectively, **17.20% and 19.40%** of final tape MWh had traded before 09:55; the medians across quarters were 15.03% and 17.33%. All 1,536 quarters had both a whole-session and a post-gate settlement mark. On the challenger’s identical fills, excluding pre-10:00 prints reduced net by **€19.84 and €43.58**. It also removes trades in the five-minute bid-to-gate gap. A contest using only post-gate trades would give the challenger first place in primary and second in replication. [Replay](replay_partial_vwap.py)

| Control or challenger at €2/MWh | Frozen half-width | Primary whole / post-gate net | Replication whole / post-gate net |
|---|---:|---:|---:|
| DA | €6 | −€21.40 / −€51.86 | €95.61 / €70.59 |
| IDA2 | €2 | −€7.18 / −€41.71 | €87.58 / €46.49 |
| Observed VWAP | €2 | €24.75 / −€17.03 | €106.40 / €54.65 |
| Half IDA2, half observed | €12 | €18.30 / −€14.93 | €115.27 / €75.60 |
| Half recent, half observed | €2 | €65.21 / €35.26 | €113.40 / €66.65 |
| Historical basis | €12 | €11.27 / −€16.49 | €97.92 / €59.27 |
| **Volume forecast** | **€2** | **€93.68 / €73.83** | **€117.42 / €73.84** |

| Whole-session risk and activity | Primary | Replication |
|---|---:|---:|
| Auction buys / sells (MWh) | 7.825 / 6.475 | 9.575 / 4.925 |
| Net per accepted MWh | €6.55 | €8.10 |
| Positive dates | 13/16 | 12/16 |
| Dates beating strongest control in that cohort | 8/16 | 7/16 |
| Worst day / maximum drawdown | −€4.66 / €4.66 | −€6.93 / €12.49 |
| Best day as share of total net | 43% | 44% |
| August / September / October / November net € | −0.94 / 16.60 / 12.60 / 65.41 | −0.81 / 71.34 / 41.93 / 4.96 |
| Paired difference vs strongest, 95% total € | [−3.64, 73.14] | [−35.05, 37.98] |

Pooling all 32 days after the separate tests gives €211.10 against €178.61 for the single strongest fixed control, half recent and half observed. That is a €32.49 advantage, about 18.2%. Each 16-date interval resamples the paired daily difference within delivery month and conditions on the chosen comparator. The two cohorts share calendar months and market regimes. Event-time stamps establish which trades occurred before bidding. The retrospective end-of-day workbooks cannot establish when a contestant would have received them. To apply this rule the contest must provide those trades before the gate, accept the modeled auction orders, and define the stated settlement. [Primary sample tape](https://www.ote-cr.cz/pubweb/attachments/27/2026/month08/day02/IM_STANDARD_TRADE_02_08_2026_EN.xlsx) · [Replication sample tape](https://www.ote-cr.cz/pubweb/attachments/27/2026/month08/day05/IM_STANDARD_TRADE_05_08_2026_EN.xlsx)

Both sets of 16 workbooks were first retrieved after the rule freeze at 12:34:28 UTC on 28 November 2026. All 32 were absent from the earlier Czech caches. For each set, hash each workbook and build lines in date order as lowercase SHA-256 hex, two spaces, YYYY-MM-DD.xlsx, newline. The SHA-256 of those lines was `67e0dc5a58ff12b538b2f32a94fc7fe16c1d85e888a00fe7d1b53d9aabbc37be` for primary and `02837954b2814cd7944d97e8070736cab3d468e3ca4af1b62f139ed6a416385e` for replication.



## Protocol before development scoring

Assume a contest lets the trader submit two-sided, price-taking IDA3 bids for the 48 afternoon delivery quarters and automatically cash-settles at the whole-contract native quarter-hour continuous VWAP. This specified settlement rule is essential. At 09:55 local freeze all bids, which precedes the Czech 10:00 gate. Accept strictly through-limit orders at the IDA3 clearing price, cap each quarter at 0.1 MW (0.025 MWh) and require at least 0.25 MWh of publicly cleared same-side local volume. Each accepted lot pays €2/MWh round trip, with a €10/MWh stress on unchanged orders. Debit €250/MWh gross for an entered position with no settlement mark. Apply the exact same fills to a second settlement comprising only prints timestamped at or after 10:00. Prints from 09:55 to 10:00 enter the whole-session payoff but are unavailable to the decision. Tape trades and reported volumes after 09:55 enter no features.

Use the independently dated 7th, 14th and 21st of January–July 2026 for development, with January–March for initial fitting and April–July for twelve walk-forward validation dates. Reserve two disjoint 16-day samples. Primary is the 2nd, 9th, 16th and 23rd in August through November. Replication is the 5th, 12th, 19th and 26th of each month, replacing 26 November with 24 November to keep the study inside the previously archived annual price panel through 25 November. None of these 32 native tapes appeared in the original 33-day or subsequent 32-day Czech native studies. The separate March 2, 2026 example also misses these dates. DA, IDA and blended-index aggregates in these months have been examined before, including the whole historical IDA3 auction series. The new held-out object is the timestamped native-tape signal, its realized settlement and the corresponding strategy payoff. Freeze code, controls and selected variants in Git before downloading either 16-day sample. Held-out native outcomes will never be added to training.

Compare six active controls with equal access and identical entry mechanics: DA, IDA2 with DA fallback, observed pre-09:55 native VWAP, 50:50 IDA2/observed blend, 50:50 recent (08:55–09:55)/observed blend, and IDA2 plus a historical same-quarter median native-settlement-minus-IDA2 adjustment. When the recent window has no prints, use all observed native trades; absent any, use IDA2 then DA. Include no trade. For each active control separately choose its best quote half-width among €2, €6 and €12/MWh in development, maximizing total net cash. Compare three challengers on the same grid. A volume-weighted forecast estimates the final VWAP using currently observed cash and a forecast of future native volume and price. A ridge estimates both the future tape and IDA3 clearing price from strictly gate-available inputs. A conditional variant also adjusts for how much an unexpectedly cheap or expensive auction historically carried into the future tape, while leaving known pre-gate cash fixed. Select the single challenger and width by total development net, breaking ties by model declaration order, then narrower width. Fit the two reserved cohorts with the same 21 development tapes. Call the advantage large only if each cohort has positive net, beats at least five of the six independently tuned controls and exceeds a positive median-control net by at least 25%. Report best control and paired date-level uncertainty, concentration, stress, the realized share of index volume already known, and both settlement variants. [Czech product rules](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets) · [Earlier native-tape study](czech-native-challenger.md)

## Development result and frozen bid

The winner uses the volume forecast with **€2/MWh** half-width. At 09:55 let E be the observed MWh for the exact quarter. Estimate remaining MWh F from the historical median after 09:55 in that quarter on development tapes. Give the observed VWAP weight E/(E+max(F,0.025)). The estimate of the remaining price averages two quantities: the current quarter’s 08:55–09:55 VWAP, and its IDA2 price plus the median recent-VWAP-minus-IDA2 premium over the centered five-quarter afternoon neighborhood. Trim neighborhoods at either end of the afternoon curve. For both reserved cohorts the volume medians come from the same 21 development dates. Submit a buy ceiling at the weighted forecast minus €2 rounded down to cents and a sell floor at forecast plus €2 rounded up. Award a fill only when the IDA3 price crosses the limit strictly and reported same-side volume permits the entire lot. [Replay source](replay_partial_vwap.py)

| Development net at €2, 12 validation dates | €2 quote half-width | €6 | €12 |
|---|---:|---:|---:|
| Volume forecast | **€20.98** | €15.75 | €4.06 |
| Remaining-price ridge | −€32.65 | −€16.94 | −€5.44 |
| Conditional ridge | −€46.70 | −€31.16 | −€8.13 |
| DA | −€11.37 | **−€9.25** | −€20.27 |
| IDA2 | **−€19.78** | −€21.37 | −€24.00 |
| Observed VWAP | **€0.58** | €0.07 | −€2.55 |
| Half IDA2, half observed | −€14.08 | −€10.86 | **−€9.06** |
| Half recent, half observed | **€13.61** | €11.67 | €3.02 |
| Historical basis | −€35.93 | −€29.80 | **−€23.69** |

Before the bid cutoff, all 576 development-validation quarters had native prints. They represented 12.55% of eventual MWh overall and a median 9.44% per quarter. The winner bought 4.525 MWh and sold 4.325 MWh, earning €2.37/MWh. The best control earned €13.61 and the active median was −€9.16. The winner beat every control in total and the strongest on 6/12 dates. Its paired total advantage of €7.37 had a month-stratified 95% date-bootstrap interval of −€1.42 to +€17.62 (10,000 draws, seed 17). The same fills earned €12.91 with post-gate-only settlement. Raising the cost to €10 reduced whole-session net to −€49.82. The largest positive day supplied 60% of net, with worst day and maximum daily-close drawdown of €18.65. The active median failed the large-advantage condition in development. [Replay source](replay_partial_vwap.py)

Run with the English 2026 market workbook and daily trade tapes named YYYY-MM-DD.xlsx. Switch the stage to `primary` or `replication` for the reserved tests. The `--download` flag fetches missing daily tapes. The volume field is OTE’s total trade MWh for the exact quarter-hour contract. The index contains native quarter-hour prints only. [Annual archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip) · [Daily tape example](https://www.ote-cr.cz/pubweb/attachments/27/2026/month01/day07/IM_STANDARD_TRADE_07_01_2026_EN.xlsx)

```sh
python3 research/methods/replay_partial_vwap.py development Annual_report_2026_V0_markets_RRD.xlsx /tmp/sfh-trade-windows
```
