# Physical spread and corrected clearing price

The one-row physical candidate replays at **€66,044** against **€17,991** for the original V3 limits from 12 April through 10 May 2025. One day, 24 April, supplied €44,007 of the €48,053 advantage. The remaining 28 days supplied €4,046. The first eight consecutive predeadline physical books, 16–23 May, earned €37,276 against €15,743 for V3. Three days won, two lost and three tied. The 23 May gain supplied €16,936 of the €21,533 difference. This is a paper strategy. [Shared ideas](../../../ideas.md) · [Competition rules](../../../task/README.md)

| Released curve replay at 20 MW per hourly side | 12 April–6 May, 600 hours | 7–10 May, 96 hours | Combined | Worst day |
|---|---:|---:|---:|---:|
| Original V3 | €5,758 | €12,233 | €17,991 | −€19,916 |
| Corrected clearing, V4 physical spread and 25% trailing spread | €21,501 | −€510 | €20,991 | −€15,737 |
| Same limits with the V4 physical spread alone | €23,973 | €11,806 | €35,779 | −€17,921 |
| Corrected clearing and two-stage physical spread blended with pinned V3 | €51,873 | €14,171 | €66,044 | −€14,754 |

Re-clearing the same prices at an equal 1 MW trial size earned €3,399 for the physical model and €1,013 for V3 across the 29 retrospective days. On the first eight forward days the corresponding result was €1,886 and €702. Auction impact makes linear scaling unreliable. Add `--cap 1` to either scoring command below for that comparison.

Charging €5 per filled MWh leaves €14,562 for the two-stage candidate and −€40,162 for V3. The candidate beat V3 on 16 days and tied once. Each hour uses the published curve with our submitted orders removed. Reinserting the actual orders recovered the published price and both fills within 0.002 for all 696 hours. The V3 comparison uses the original submitted prices, with archived predeadline V3 shadow limits scaled to 20 MW on the three calibration dates when the live order size was 1 MW. All counterfactuals keep opponents' orders and realised settlement fixed. [Curve scorer](score.py)

## Inputs and fit

The model reconstructs Karol's formulas from the shared ideas. The original scripts and referenced thermal research note were absent from the available Git branches. We fixed the model once using 19,687 released hourly labels from 2023 through 31 March 2025 at 11:00 UTC. The original DA and physical fits used different eligible selections on the overlapping 31 December 2024 archive/live boundary. Separate training panels preserve each original selection. Each model was refitted and compared against its original fitted parameters by checking all 696 holdout forecasts. Use `verify.py` with the two refit files in the selected data directory to reproduce that check. The training and features use the V4 implementation from commit `ebce618` and the spread model from V3 commit `f0b3bba`. The manifest pins the feature blobs, code, fitted models, training panel, and Python dependency lock. [Manifest](manifest.json) · [Frozen inputs](frozen.py)

Each delivery day's gas, coal and carbon prices use the matching maturity and latest trade timestamp at or before D−1 noon UTC. Backfilled raw quote rows resolve the one-day stale prompt in the writer's ledger. Earlier price vintages contribute only when the recorded timestamp qualifies. The DA fit adds a gas cost of `1.69 × gas + 0.33 × CO₂`, seven-day prompt changes, fuel-switch cost, and utilization hinges at 0.21, 0.40 and 0.53. The corrected price adds 0.65 times the equally weighted 3-day and 7-day mean residual for the same UTC product. All prior DA outcomes are public at gate, including D−1 afternoon. The trailing spread uses only the 24 delivery hours ending by the simulated gate. [Gate rules](../../../task/data-and-timing.md) · [Clearing model](candidate.py)

The two-stage model estimates actual minus expected load, wind, solar and available thermal MW with separate Ridge and gradient-boosted regressions. Its price response is a linear regression fitted only on prior realised values. On the training frame it explained 93.26% of spread variation when fed realised errors. Held-out correlations between predicted and realised errors were 0.144 for load, 0.290 for wind, 0.251 for solar and 0.473 for thermal. Blending its spread equally with V3's forecast raised spread correlation to 0.165 across the 696 hours, against 0.089 for V4 and 0.047 after adding 25% trailing spread. Wind and thermal features include the completed D−1 11:00 product. For the hybrid one-row limits we use `corrected_DA + clip(2 × blended_spread, -35, 35)` as center, with a half-width of `10 + 5 × slope(util) × 10 MW`. [Physical model](physical.py)

## Paper capture

The predeadline recorder requests the active brief, gate-bounded forecast revisions, exact maturity quotes and previous two days of released fundamentals. A second server status confirms the same round is still open after the book is written. Each receipt records that server timestamp, deadline, model hashes and book SHA-256. The trailing and no-trailing forecasts began 13 May. The two-stage physical book began 16 May. Receipts from 19 May onward also record the game identifier for the guarded adapter. [Capture](forward.py) · [Read-only adapter](book.py)

Run from the repository root with the shared Python 3.12 environment and the organizer kit installed. The recorded evidence for this workstation uses the following two directories. Input artifacts remain private to the workstation. Each command below reads released data or writes a local research artifact.

```sh
export SFH_THERMAL_DATA=/private/tmp/sfh-thermal-gate
export SFH_THERMAL_MODELS="$HOME/.local/state/sfhackathon/research/thermal-gate"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
uv run --locked python research/methods/thermal_gate/score.py
uv run --locked python research/methods/thermal_gate/score.py --forward
```

Use `candidate.py train` and `physical.py train` to refit from the private training snapshots, with the new pickle files written separately. Use `candidate.py offline` and `physical.py offline` to recompute retrospective limits from the frozen models and released data, then score them. One instance each of `forward.py` and `follow.py` records future eligible rounds and grades newly settled curves. The live writer can independently call `physical_orders(status, brief, directory, mw)` to obtain a validated order list from the current predeadline capture. The adapter verifies the game, round, gate, deadline, 24 products, 20 MW phase, checksums and finite uncrossed limits. In a read-only walkthrough on 20 May it returned 48 valid 1 MW orders priced from €12.3357 to €89.0794/MWh.
