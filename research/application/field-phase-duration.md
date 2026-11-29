# Can a broad field rally be called before bidding?

**The last public rally persisted through the next two score updates on 8 of 34 occasions. A broad loss persisted on 5 of 24.** The two updates bring the scoreboard from its last pre-opening observation to noon on the new book’s delivery day. Neither the last phase nor a three-day breadth forecast beat the historical phase frequencies for the two score windows overlapping the book. The data give little support for timing a V3/V5 switch from rival P&L alone. [Public counts and timestamps](../methods/field-phase/noon-counts.csv) · [Walk-forward study](../../src/field_phase.py)

## What the trader could see

The fixed sample contains 147 consecutive official 12:00 UTC scoreboard snapshots from simulated September 28, 2025 through February 21, 2026. It yields 146 one-day changes under the 60 MW cap. Match all 20 rivals by ID, excluding 2Good2BeTrue. Growth means at least 14 earned strictly positive EUR during the interval. Loss means at least 14 earned strictly negative EUR. Zeros stay in the denominator. There were 48 growth, 36 loss and 62 mixed intervals. These measures describe rival portfolios in the aggregate. Teams can earn money trading in opposite directions. [Public standings](https://hackathon.ana.secfo.dev/) · [Score release rules](../../task/data-and-timing.md)

Let G be the simulated gate noon and D the following delivery date. The study requires that both source snapshots through G−1 noon were observed before the scheduled real start, a conservative bound for actual opening. It also filters every historical training label by its server receipt time. It uses the official round schedule from paired public status when present, otherwise the 60 MW round’s archived deadline minus 30 seconds. Missing recent receipts skip the gate. A later same-round leaderboard read can update a display during bidding, but the strict pre-opening forecast uses G−1. Date-mapped wall-clock standings and multi-day deltas are excluded. [Gate and release timing](../../task/README.md#competition-clock-and-caps)

| Update after last pre-opening observation | Score interval ends | Overlap with the book for D |
|---|---|---|
| 1 | G noon | Before the book |
| 2 | D noon | D’s first 12 hours, plus the preceding afternoon |
| 3 | D+1 noon | D’s last 12 hours, plus the following morning |
| 4 | D+2 noon | After the book |

## How long did growth and loss last?

Each row counts out-of-sample opportunities with the indicated starting phase. An interval of mixed or opposite returns ends the run, even if the original phase subsequently returns. The 30-observation warm-up is applied separately to each horizon. Nearby observations overlap.

| Starting phase | One more update | Two consecutive updates | Three consecutive updates |
|---|---:|---:|---:|
| Growth | 15/34 (44%) | 8/34 (24%) | 3/34 (9%) |
| Loss | 10/24 (42%) | 5/24 (21%) | 2/23 (9%) |
| Newly entered growth | 7/17 (41%) | 5/17 (29%) | 1/17 (6%) |
| Newly entered loss | 5/15 (33%) | 3/15 (20%) | 2/14 (14%) |

## Could the gate forecast identify the next phase?

For each horizon, fit on previously released outcomes only. The baseline estimates the unconditional class frequencies with one pseudocount per class. The phase model uses starts matching the last known phase, shrinking toward the baseline with six observations. A second exploratory model weights earlier outcomes by similarity of the average signed breadth over the three preceding noons and by whether the target noon falls on a weekend. It gives a half-weight to a calendar mismatch and decays by a factor of e per 0.30 difference in signed breadth. Hyperparameters are fixed across gates. The table gives the multiclass Brier score, the mean sum of squared probability errors across the three classes. Lower is better.

| Target | Graded gates | Frequency baseline | Last phase | Three-day breadth and calendar | Hard last-state hit rate |
|---|---:|---:|---:|---:|---:|
| G noon | 101 | 0.657 | 0.660 | 0.652 | 47.5% |
| D noon | 99 | 0.667 | 0.682 | 0.680 | 45.5% |
| D+1 noon | 97 | 0.661 | 0.687 | 0.676 | 34.0% |
| D+2 noon | 95 | 0.660 | 0.685 | 0.675 | 34.7% |

At newly observed phase changes the last-phase model’s Brier was 0.655 against 0.663 for the baseline at D noon (49 gates), then 0.680 against 0.650 at D+1 noon (48). At D noon its growth forecasts below 35% averaged 30%, and growth actually occurred 39% of the time (61 gates). Forecasts from 35% up to 50% averaged 39%, with 24% actual growth (38 gates). For D+1 noon, the highest growth bin averaged 52%, with 31% actual (13 gates). No last-phase forecast reached 65% for either growth or loss. This sample supplies no reliable high-confidence switch or multi-day holding period.

## Example from the February 21 gate

For Sunday, February 22 delivery, the last qualifying score pair ended February 20 noon with seven rivals gaining and 13 losing. Both snapshots had been seen by 00:42:37 UTC on the organizer’s real clock. The next round was scheduled for 00:43:00. Its February 21 noon board was first observed at 00:43:05 and played no part in this forecast. At opening, the last-phase probabilities for the score interval ending February 22 noon were **32% growth, 48% mixed, 20% loss**, against unconditional frequencies of 34%, 42%, 25% (rounded). For the interval ending February 23 noon they were **31%, 39%, 30%**. Neither estimate establishes which book earns more. A strategy comparison needs paired V5 and V3 cash at the same size on the same products. [Recorded cuts](../methods/field-phase/noon-counts.csv) · [[top-three-public-returns|Public return attribution]]

## Reproduce

The compact panel contains only daily counts, the two-snapshot receipt bound, scheduled starts and the public game/revision identifiers. Run the study directly on the checked-in panel. The optional CSV supplies one probability vector per gate and horizon.

```sh
uv run python src/field_phase.py research/methods/field-phase/noon-counts.csv --forecasts /tmp/field-phase-forecasts.csv
```

To rebuild the panel from local receipts, add `--boards "$BOARD" --centers "$CENTERS" --through 2026-02-21`. To calculate a new strict pre-opening forecast from previous observations, append `--gate YYYY-MM-DD --opens-at REAL-UTC-TIMESTAMP`. The new gate requires the prior day’s complete board and at least 30 historical transitions. No current gate outcome is required.
