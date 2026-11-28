# Which day-ahead schedule paid for a small Czech battery?

**Scheduling from the four-week mean price for each delivery quarter earned the most of the pre-gate policies across all three historical windows.** In January–July it earned €55,790 after wear, or €268 per eligible day for the asset. The fixed overnight-charge/evening-discharge schedule earned €6,074. A schedule given the actual future prices earned €65,829 on the same state-of-charge grid. These figures measure the cash contribution from dispatch before fixed costs. [Replay code](replay_battery_dispatch.py)

## Historical dispatch results

Each cell shows total euros after the assumed €4 wear per MWh discharged. The first two periods cover eligible dates within the stated months. The November window starts on the 2nd and ends on the 25th. Each column uses identical days for all six policies.

| Daily policy | Jan–Jul · 208 days | Aug–Oct · 89 days | Nov 2–25 · 24 days |
|---|---:|---:|---:|
| Idle | €0 | €0 | €0 |
| Fixed overnight charge, evening sale | €6,074 | €8,942 | €2,887 |
| Yesterday's prices | €53,598 | €28,453 | €3,463 |
| Last week's prices | €53,207 | €29,431 | €3,960 |
| Four-week profile | **€55,790** | **€30,920** | **€4,227** |
| Oracle, realized prices known | €65,829 | €36,511 | €6,145 |

The four-week policy sold **874.8 MWh** across 208 days while the fixed policy sold 374.4 MWh. The optimizer could cycle several times in a day. Both the amount moved and the timing of trades contributed to the score difference. Its primary €55,790 included one losing day, compared with 72 losing days for fixed dispatch. One day of losses at a 28-day averaged input is feasible because the schedule is settled against that day's actual prices. [Replay code](replay_battery_dispatch.py)

| Four-week dispatch | Grid purchases | Grid sales | Net €/day at €4 wear | Total € with zero wear | Total € at €12 wear | Losing days at €4 |
|---|---:|---:|---:|---:|---:|---:|
| Jan–Jul | 972.0 MWh | 874.8 MWh | €268.22 | €59,289 | €48,791 | 1 |
| Aug–Oct | 441.1 MWh | 397.0 MWh | €347.42 | €32,508 | €27,744 | 1 |
| Nov 2–25 | 109.9 MWh | 98.9 MWh | €176.13 | €4,623 | €3,436 | 2 |

## A separate physical trading problem

The asset buys energy from and sells energy to the Czech day-ahead auction. Its payoff comes from price differences between delivery quarters. There is no intraday mark. The exercise applies if the team receives an asset with comparable permissions and constraints. It assumes a price-taking 1 MW grid connection, full acceptance of each scheduled trade, 2 MWh of internal capacity, 90% charging efficiency, lossless discharge and zero self-discharge. The battery opens and closes each local day empty. It cannot charge and discharge simultaneously. For a quarter, 1 MW sustained for 15 minutes corresponds to 0.25 MWh. [Czech auction data and field definitions](czech-spread-model-comparison.md) · [Related storage research](intraday-execution-and-flexibility.md)

Before scoring, we chose the following daily policies and fixed the optimization cost at **€4 per MWh discharged**, representing assumed cycling wear. A sensitivity calculation values precisely the same schedules with €0 or €12 wear. The scores exclude capital costs, financing, fixed operations, network tariffs, taxes, imbalance charges and degradation beyond the specified wear.

| Policy | Schedule chosen before the day-ahead gate |
|---|---|
| Idle | Stay empty all day. |
| Fixed | Charge 1 MW from midnight to 02:00. Discharge 0.9 MW from 18:00 to 20:00. This buys 2 MWh, stores 1.8 MWh and sells 1.8 MWh every eligible day. |
| Yesterday | Optimize against the 96 day-ahead clearing prices for D−1, which cleared on D−2. |
| Week | Optimize against the 96 day-ahead prices for D−7. |
| Four-week profile | Optimize against each quarter's mean day-ahead price on D−29 through D−2, requiring at least 20 prices per quarter. |
| Oracle | Optimize on the realized delivery-day prices. Only this retrospective upper bound sees them before scheduling. |

The dynamic program enumerates state of charge at 0, 0.225, …, 1.800 and 2.000 MWh. From each level it can wait or move to either adjacent level per quarter. The usual upward move draws 0.25 MWh and the downward move supplies 0.225 MWh. The final step into and out of full capacity moves 0.20 MWh internally. The model therefore uses at most 0.9 MW on discharge, within the 1 MW grid limit. Its oracle bounds these discrete policies. A continuously adjustable battery could do better. At each quarter the program adds immediate cash after wear to the value of its next inventory level. This accounts for the value of saving capacity for a later trough or saving stored energy for a later peak. It always has the idle schedule available and rejects paths ending with positive inventory. Forecasts fix the entire schedule before the gate. [Replay implementation](replay_battery_dispatch.py)

## Reproduction

Run against the English OTE V0 workbooks, with the dependencies of the spread replay installed. The replay restricts each date window to days with all 96 quarters eligible in the shared spread panel and all candidate DA forecast curves complete. Clock-change days and lag-related omissions are shared across policies. This common historical sample includes a retrospective intraday data-availability filter for comparability with earlier work. Live DA dispatch itself needs no intraday prices. The archived price versions do not reconstruct revisions or feed delays. [2025 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 archive](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)

```sh
python3 research/methods/replay_battery_dispatch.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx
```
