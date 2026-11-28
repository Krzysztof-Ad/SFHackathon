# Can the frozen Slovak spread rule transfer to Iberian continuous contracts?

## Held-out results

**Spain favored the four-week mean over the hybrid in nine of the ten primary months.** At €2/MWh the hybrid earned €8,182 versus €15,418 for the mean, 46.9% less, despite trading 47 more MWh. The gap averaged −€24.04 per scored day, with a paired seven-day block interval of −€42.27 to −€9.53. It beat the mean on 136 of 301 scored days and only in May on monthly totals. The primary coverage rule passed. November reversed the ordering: on equal volumes the hybrid earned €1,595 more, or 34.1%. These two windows give opposing answers about the same unchanged model. Both use automatic settlement at the published weighted price. [Frozen protocol](https://github.com/Krzysztof-Ad/SFHackathon/commit/1240b5d) · [Calculation](replay_iberian_spreads.py)

| Spanish policy at €2/MWh | Jan–Oct net | Jan–Oct MWh | Jan–Oct drawdown | Nov 1–27 net | Nov MWh |
|---|---:|---:|---:|---:|---:|
| Hybrid | €8,182 | 6,769 | €1,570 | **€6,265** | 624 |
| Four-week mean | **€15,418** | 6,722 | €1,300 | €4,670 | 624 |
| Four-week median | €10,251 | 6,415 | €1,004 | €4,252 | 609 |
| Last week | −€6,165 | 6,984 | €7,209 | €2,250 | 607 |
| Daily mean-based pairs | €13,488 | 5,404 | €922 | €3,576 | 622 |
| Within-hour spread pairs | €19 | 698 | €247 | −€85 | 104 |
| Within-hour day-ahead pairs | −€16,740 | 7,160 | €16,760 | −€677 | 624 |
| No trade | €0 | 0 | €0 | €0 | 0 |

Primary net per traded MWh was €1.21 for the hybrid and €2.29 for the mean. November gave €10.04 and €7.48. The hybrid beat the mean on 17 of 26 November days. The paired interval was €0.69 to €127.08/day around a €61.34/day advantage. The hybrid’s worst day and drawdown in that window were both €673 versus the mean’s €576 worst day and €649 drawdown. Charging €10/MWh on the original orders took the hybrid to −€45,970 in the primary window and +€1,273 in November, versus −€38,358 and −€322 for the mean. Raising the entry hurdle to €10 as well yielded −€2,026 and +€3,566 for the hybrid, versus −€4,363 and +€689 for the mean. Drawdowns use running daily-close cash with zero initial equity. [Calculation](replay_iberian_spreads.py)

| Market and period | Ordinary days | Complete marks | Common eligible days | Observed continuous quarters |
|---|---:|---:|---:|---:|
| Spain, Jan–Oct | 302 | 302 | 301 | 28,992 / 28,992 |
| Spain, Nov 1–27 | 27 | 27 | 26 | 2,592 / 2,592 |
| Portugal, Jan–Oct | 302 | 40 | 0 | 24,699 / 28,992 |
| Portugal, Nov 1–27 | 27 | 4 | 0 | 2,363 / 2,592 |

Portugal supplied a median of 86 observed quarters per primary date and 90 per replication date. The fixed policy masks any incomplete day before forming its rolling history, and requires at least 20 usable observations in 28 days as well as a weekly lag. This combination left no common Portuguese scoring dates. Spain lost one evaluation day in each period because the previous week's clock-change day had been excluded. The volume check preserved 11 genuine zero-valued Spanish marks and 74 Portuguese zero-valued marks in the primary period. [OMIE volume-per-contract report](https://www.omie.es/en/market-results/daily/continuous-intradaily-market/volume-per-contract?scope=daily&date=2025-12-15&system=2)

## Protocol before acquiring 2026 marks

Spain is primary and Portugal is a secondary check. Apply the unchanged Czech-designed hybrid spread forecast, all seven control policies, position limits, €2/MWh entry hurdle, €2 charge, €10 cost stresses and seven-day block interval from [[external-market-transfer]]. Use OMIE delivery dates from 1 October 2025 for warm-up. Score 1 January–31 October 2026 and the separately reported 1–27 November replication. The January–October success bar is the Slovak bar: positive cash, at least 15% over the strongest total-cash control, at least 5% advantage in €/traded MWh over that same control, six winning months, positive lower 95% paired block bound, at least 85% of ordinary delivery days and 70% in every month. In November report the paired economic result and coverage separately; a single calendar month cannot meet a six-month condition. All comparisons use only the identical eligible days within each zone. These neighboring markets share an operator, a clock and some coupled trades. [Frozen Slovak forecasting and scoring functions](replay_external_spreads.py)

The only file-schema probe used 15 December 2025. Read each market day's numbered quarter from OMIE `MARGINALPDBC` (Portuguese then Spanish columns) and `PRECIOS_PIBCIC` (Spanish then Portuguese location-specific volume-weighted continuous price across the contract's trading rounds). Preserve negative and zero prices. An all-zero continuous min/max/mean triple is ambiguous. For such a quarter require positive matched buy **or** sell power in OMIE's separate daily volume-per-contract result, selected explicitly for Spain or Portugal. Otherwise leave the mark missing. On the probe day Portuguese period 2 had 31.9 MW sold and zero purchased, with a VWAP of €94.20/MWh. Periods 1 and 4 had zero power in both directions. Spanish period 1 had €89.89/MWh continuous and €87/MWh auction. Use OMIE's common central-European delivery clock for both zones and exclude 92/100-quarter change dates. No fill or liquidity inference follows from a nonmissing VWAP. [File specification, pp. 13 and 48](https://www.omie.es/sites/default/files/2025-09/formato_ficheros_inf_pub_137.pdf) · [Quarter-hour continuous launch](https://www.omie.es/sites/default/files/2025-03/instruccion_1_2025_es_0.pdf) · [Probe continuous prices](https://www.omie.es/es/file-download?parents=precios_pibcic&filename=precios_pibcic_20251215.1) · [Probe Portuguese matched volume](https://www.omie.es/en/market-results/daily/continuous-intradaily-market/volume-per-contract?scope=daily&date=2025-12-15&system=2)

Use the same D−2 cutoff, whole-day spread mask and controls as the original. Gaps stay in the calendar and can affect weekly and rolling forecasts. No retuning, backfilling or fallback zones. [Source adapter](replay_iberian_spreads.py)


## Reproduce

The data adapter downloads version 1 of each daily file and matches delivery-period numbers across the two products. OMIE’s later file layout removes Moroccan columns. The released reader was corrected to select the predeclared ES/PT fields by column name, and to read thousands separators in Spanish decimal-comma fields. These format corrections preceded pooled scoring. Both runs call the frozen Slovak forecasting and scoring functions. Inputs retrieved on 28 November 2026. [OMIE archive](https://www.omie.es/en/file-access-list) · [Source adapter](replay_iberian_spreads.py)

```sh
python research/methods/replay_iberian_spreads.py /tmp/omie-iberia
python research/methods/replay_iberian_spreads.py /tmp/omie-iberia --november-replication
```

The script prints full SHA-256 digests of canonical auction and continuous panels before evaluation. Primary prefixes were `29aa87873628` / `108447d3d968` for Spain and `71a00d7b211e` / `db08fb52e788` for Portugal. Panels extended through November had prefixes `1cab4e8c8197` / `eb3ae51b08f2` for Spain and `4af6ca060e07` / `ad0e21fb8234` for Portugal.
