# Reducing the side V3 expects to fill

The accepted 60 MW V3 book lost €77,721.50 over August 23–26. It sold 1,480.27 MWh for a €73,207 loss and bought 228 MWh for a €4,514 loss. The day-ahead forecast missed the clearing price by €8.42/MWh on average in absolute value. The spread forecast missed by €49.20/MWh. Across the hours and quantities that actually sold, V3 expected a spread of −€7.61/MWh and the published spread was +€49.46/MWh. Its day-ahead price forecast was €13.55/MWh below clearing on those sale volumes. The two forecast components together reproduced every original hourly native midpoint to €0.00005/MWh or better. [Hourly inputs and fills](discovery-hours.parquet) · [Model reconstruction](capture_components.py)

| August delivery | Actual / predicted mean DA, €/MWh | Actual / predicted mean spread, €/MWh | Buy / sell MWh | Official P&L | One-sided rule minus V3 |
|---|---:|---:|---:|---:|---:|
| 14 | 136.67 / 143.43 | 76.78 / −1.65 | 306 / 90 | +€23,002 | +€1,050 |
| 15 | 126.39 / 128.01 | 56.99 / 1.29 | 259.69 / 126 | +€30,908 | −€1 |
| 23 | 51.13 / 51.50 | −5.21 / −0.76 | 174 / 174 | −€9,728 | +€1,766 |
| 24 | 74.48 / 63.30 | 58.79 / −0.35 | 12 / 450 | −€28,706 | +€6,495 |
| 25 | 93.78 / 86.87 | 21.88 / −3.20 | 42 / 384 | −€14,413 | +€7,060 |
| 26 | 99.18 / 95.94 | 55.81 / −7.99 | 0 / 472.27 | −€24,875 | +€4,642 |

On August 14–15 the day-ahead forecasts exceeded actual clearing, allowing substantial purchases. Both days profited despite large upside spread misses. On August 24–26 the day-ahead forecasts fell below clearing, most fills were sales, and the upside spread miss cost money. August 23 had balanced daily bought and sold energy yet lost on both sides because the hourly clearing and settlement differed. [Daily cash, trigger counts and fills](discovery-daily.csv)

## Discovery on 27 settled delivery days

At the corrected gate day-ahead forecast, compute marketable V3 buy MW less marketable V3 sell MW. If both the physical-only and V4 spread forecast have the opposite sign, halve native rung volume on the forecast marketable side. All 480 limit prices stay fixed. On July 31–August 22 this rule earned €418 more than native V3. It cost €5,834 across the 20 dates when V3 earned money and recovered €6,252 across the other three. August 23–26 supplied €19,963 incremental cash over 32 triggered hours. Equally reducing both sides on those hours by a quarter saved €9,874. Halving both sides every hour saved €38,283 across the four losing dates and sacrificed €125,359 in the earlier 23. We selected the one-sided rule after inspecting the August losses. [Discovery cohort](discovery-daily.csv) · [Frozen rule and adverse controls](design.json)

The implementation evaluates all 24 products, confirms accepted orders against the local ledger, removes those exact orders from the released curve and validates their reinsertion against official clearing and fills. Each paper variant is separately inserted at its edited volumes and receives the same published settlement. Simulated dates September 10–21 were frozen on September 6 at 23:18:30 UTC server time. One unchanged, one balanced, one inverted and one unconditional half-volume book accompany each one-sided book. [Registration](precommit.json) · [Observer](observe.py) · [Grader](grade.py)

The component reconstruction imports the frozen thermal analysis helpers from revision f10bbf2. Set PYTHONPATH to that checkout’s research/methods/thermal_gate and SFH_THERMAL_DATA to the private thermal source archive. Pass the delivery dates and an output directory. The input archive contains the saved gate brief, pre-gate commodity vintages and released outcomes. [Frozen source loader](https://github.com/Krzysztof-Ad/SFHackathon/blob/f10bbf2a88ab366d75ec44e5d15ea92cac4c8fed/research/methods/thermal_gate/frozen.py)

## Prospective results, September 10–21

All 12 consecutive delivery dates had hashed books before auction close, with 15.22–17.16 seconds left on the server clock. The two forecasts opposed the expected V3 execution in 45 of 288 hours. The rule halved the original offer size in 34 hours and the bid size in 11. The comparison uses exact native V3 at full size on each round, including rounds where the actual live writer used a different policy. [Saved orders and server timestamps](receipts/) · [Source and official hashes](receipt-index.csv) · [Frozen hourly decisions](forward-decisions.parquet)

| Strategy | Cash | Gross MWh filled | Worst day | Daily-close drawdown |
|---|---:|---:|---:|---:|
| Full V3 | +€93,185 | 5,599.6 | −€1,716 | €1,716 |
| One-sided rule | +€93,610 | 5,014.2 | −€1,716 | €1,716 |
| Balanced reduction on triggered hours | +€93,217 | 5,297.1 | −€1,716 | €1,716 |
| Reduce the opposite side | +€92,639 | 5,572.6 | −€1,716 | €1,716 |
| Half volume each side, every hour | +€47,472 | 2,815.6 | −€803 | €803 |

| Against | One-sided cash difference | Days better / tied / worse | Worst daily difference | Difference excluding best two dates |
|---|---:|---:|---:|---:|
| Full V3 | +€426 | 4 / 5 / 3 | −€2,078 | −€3,152 |
| Balanced reduction on triggered hours | +€393 | 6 / 3 / 3 | −€1,249 | −€1,655 |
| Reduce the opposite side | +€972 | 6 / 3 / 3 | −€2,491 | −€3,231 |
| Half volume each side, every hour | +€46,138 | 10 / 0 / 2 | −€912 | +€17,204 |

The largest paired gain over V3 was +€2,998 on 2025-09-12 and the largest loss was −€2,078 on 2025-09-16. Halving expected sales contributed +€4,612 and halving expected purchases contributed −€4,187. Side-specific returns are descriptive splits of the completed cohort. [Daily paper cash](forward-daily.csv) · [All hourly policies and bounds](forward-hours.parquet)

The baseline calculation holds settlement fixed for all counterfactuals. Applying a charge of €5 or €15 per executed MWh yields paired differences of +€3,353 or +€9,207 versus V3, and +€1,808 or +€4,636 versus balanced reduction. A linear settlement response of −€0.0187/MWh per additional signed MWh gives +€670 versus V3. The largest full-cohort difference between strict and inclusive fill-priority cash bounds across the five strategies was €0. [Stresses, drawdowns and queue bounds](forward-summary.csv) · [Paired comparisons](forward-paired.csv)

The one-sided rule earned €426 more than V3 on €93,185 of V3 cash while trading 585.4 fewer MWh. Its worst day and drawdown matched V3, and omitting its best two dates reverses the paired gain. This cohort supports the turnover reduction more clearly than a repeatable gain in official cash. The full design and all four controls were observed through the last registered date.
