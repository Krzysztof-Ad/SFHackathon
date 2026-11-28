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

## Rotating six-hour probes

Select the six UTC products where `hour % 4 == delivery_date.toordinal() % 4`. Each policy uses the same cap in the selected hours. The figures below use the 13 consecutive predeadline physical books from 16–28 May 2025 and settled curve reinsertion. Each median is the paired daily EUR difference. Leave-best-out removes the single best daily difference for that row.

| Eligible products | MW per side | Physical EUR | V3 EUR | Difference | Median day | Leave-best-out |
|---|---:|---:|---:|---:|---:|---:|
| All 312 | 1 | 4,240 | 3,087 | +1,153 | +36 | +312 |
| All 312 | 5 | 21,174 | 15,609 | +5,565 | +182 | +1,353 |
| All 312 | 20 | 84,310 | 63,394 | +20,916 | +469 | +3,980 |
| Rotating 78 | 1 | 1,141 | 572 | +569 | +4 | +310 |
| Rotating 78 | 5 | 5,703 | 3,065 | +2,638 | +20 | +1,345 |
| Rotating 78 | 20 | 22,751 | 13,630 | +9,121 | +79 | +3,941 |

Run `score.py --forward --cap` with each of `1`, `5` and `20`, then `probe_cohort.py forward --days --end 2025-05-28` to print the individual days and matched totals. A mixed live book is removed using its actual volumes. The baseline comes from the complete 48-row precommitted V3 shadow for the same round. The official probe grader reads the local completed result, checks all live prices against the predeadline physical and V3 books, verifies each published clearing and both fills after reinsertion, and prices both the matched-size and full-size V3 books. Pass its trial JSON path to `grade_mixed.py`. For 28 May the official €17,660.61 exceeded matched-size V3 by €130.88 and full-size V3 by €2,070.46. At the six selected 1 MW hours the actual €28.79 compared with −€102.08 for same-size V3.

## Monthly refits and later-phase centers

The monthly paper comparison keeps the physical specification and recalibrates its coefficients on released labels through 11:00 UTC two days before each month's first delivery day. This allows the fitting process to finish one simulated day before that first auction. The May fit used 20,388 outcomes, ending 29 April 11:00 UTC. At 20 MW on the same 31 reconstructed May curve auctions, it earned €164,701 against €177,233 for the April-frozen physical model and €147,433 for V3. The June fit used 21,132 outcomes ending 30 May 11:00 UTC. Its first three predeadline books, 1–3 June, earned −€2,405, versus −€1,868 for frozen physical and €9,824 for V3 on the same products. The monthly model remains a paper comparison.

Set `SFH_THERMAL_MONTHS=/private/tmp/sfh-thermal-monthly` for the active observer. Run `monthly.py fit 2025-05-01` to make a versioned monthly fit and `monthly.py replay 2025-05-01` to create like-for-like reconstructed books. For scoring, set `SFH_THERMAL_DATA` to the generated `2025-05/monthly` or `2025-05/frozen` folder and pass `--curves-dir /private/tmp/sfh-thermal-gate` to `score.py`. Run `monthly.py watch` against the primary data directory for open-round monthly paper captures. The recorder shares the primary observer's timestamped numerical feature snapshot and obtains one status response after pricing. It prepares future monthly fits in advance. The first June monthly book preceded the shared snapshot mechanism and used a separately verified live gate capture. [Monthly implementation](monthly.py)

At 60 or 180 MW with ten rows, the primary observer emits gate forecasts into `$SFH_THERMAL_DATA/multirow/centers-YYYY-MM-DD.parquet` with columns `da`, `sp2`, `sp2physical`, `center`, `util`, `trail`, `trail_hours` and `sp4` on the UTC delivery index. The accompanying JSON receipt includes the round, game, gate, before/after server times, deadline, price and model hashes and the brief's original `order_constraints`. Receipts have `kind=price_centers`. Other researchers can price their own ladders from these observations and the brief limits.

[Why V3 missed individual settlements and how a gate-known switch performed](failures.md)

## Floor and sunset price response

The March-frozen physical model estimates four future errors and prices them with one linear response. A follow-up trained a distinct intercept and four slope adjustments under each of two gate-visible conditions. The floor indicator uses forecast residual demand divided by announced thermal capacity ≤0.185. The sunset indicator uses 15–18 UTC inclusive when within-day forecast residual demand exceeds the previous hour. The response fit used the same 19,687 rows and realized component-error labels as the original. The alternative retains the original four gate forecasts, spread blend, corrected DA, quote shape and 20 MW sizes. Its June quotes were reconstructed after the outcomes from genuine predeadline snapshots. The original pure and blended spreads reproduced within €0.00000001/MWh before the alternative response was applied.

| Curve replay at 20 MW | Conditional response | Original physical | Pinned V3 | Conditional minus original, first / second half | Worst day conditional / original | Edge excluding best paired day |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 Apr–10 May, 29 days | €64,334 | €66,044 | €17,991 | −€448 / −€1,262 | −€14,754 / −€14,754 | −€2,275 |
| 2–26 Jun, 25 days | €114,443 | €118,044 | €31,106 | +€987 / −€4,588 | −€17,918 / −€18,706 | −€4,593 |

After charging €5 per filled MWh the alternative lost €1,507 and €3,396 versus the original. The trial suggests little economically valuable change in how physical errors affected prices. Feeding the model the four **realized** component errors as a post-settlement diagnostic gives spread R² of 0.910 and 0.907 with the original law and 0.911 and 0.907 with the conditional law. With the four actual gate forecasts, original physical-only R² fell to −0.055 and 0.010. Its RMSE rose from €15.22 to €52.00 and from €16.28 to €53.01/MWh in these respective windows. These diagnostic realized errors never enter a priced book.

The realized DA floor also broke in live 2025. Among 4,248 released hours from 1 January through 26 June, three cleared below €8.50/MWh. On 8 June, 11 and 13 UTC cleared at €8.488/MWh and noon at −€1/MWh. This experiment keeps the original legal price limits.

With the same environment and private inputs as above, run `transmission.py --end 2025-06-26`, point `SFH_THERMAL_DATA` at its `transmission/` output and run `score.py --curves-dir /private/tmp/sfh-thermal-gate`. Restore the original data path and run `transmission_grade.py` for the paired diagnostics. The fitted response is `transmission/response.json`, SHA256 `a894c6b4bfe54ab204102515b86d799219ec7cdcf560e8ba9063c2944a3343bc`. [Response specification](transmission.py) · [Paired comparison](transmission_grade.py)

## Gate probability of a positive daily spread

The event is a positive arithmetic mean of the 24 hourly settlement-minus-clearing spreads. The weather classifier uses one row per day. It combines the four providers' physical levels, disagreement with DA weights, forecast revisions, announced thermal capacity, gate utilization, and the fully released load, wind, solar and thermal errors from D−1 00–11 UTC and the whole of D−2. It fits a standard-scaled logistic regression with fixed L2 regularization (C=0.1). The training set contains 819 complete delivery days through 30 March 2025, of which 418 had positive mean spread. It prices no orders. [Classifier and observer](shortage.py)

The retrospective check covers 91 complete days from 1 April through 30 June. The input reconstruction uses the original saved predeadline numerical snapshots beginning 2 June. Probability receipts for the frozen classifier itself start on 5 July. The fitted artifact has SHA256 `63782727d3bc1f810712210a0d6bc0b9299f88b2ab9bec375a92f8a3fc9ad8e5`.

| 2025 window | Positive days | Weather AUC | Weather Brier | Fixed training prior Brier | Calendar season only Brier | Trailing 30 fully settled days Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| April | 10 / 30 | 0.815 | 0.176 | 0.254 | 0.230 | 0.241 |
| May | 11 / 31 | 0.577 | 0.224 | 0.253 | 0.233 | 0.246 |
| June | 14 / 30 | 0.527 | 0.253 | 0.251 | 0.250 | 0.274 |
| All | 35 / 91 | 0.654 | 0.218 | 0.253 | 0.238 | 0.254 |

The model's Brier improvement over the training prevalence was 0.0346, with a 95% seven-day block bootstrap interval of −0.0055 to 0.0666. On the 75 dates with native frozen physical forecasts available, ROC AUC was 0.635 for the classifier, 0.600 for the original daily average blended physical spread and 0.576 for D−1 morning spread persistence. The lower-probability group showed the clearest separation. Among 35 days below 0.35, eight were positive and the group mean spread was −€23.93/MWh. Of 21 days above 0.50, 11 were positive and the group mean was +€0.77/MWh. Two days exceeded 0.65. On 15 June the probability was 0.654 and the realized mean spread was −€66.71/MWh. This sample supports paper monitoring and provides weak evidence for an automatic shortage-day switch. [Matched probabilities and baselines](shortage_grade.py)

Run `shortage.py fit` once to produce the model and fingerprint, then `shortage.py offline` and `shortage_grade.py --start 2025-04-01 --end 2025-06-30`. Run `shortage.py watch` for independent predeadline forecasts, which use the existing gate snapshot plus one public status response. Each local `shortage/forward/YYYY-MM-DD.json` contains its round, probability, confirmed open timestamp, and source/model digests. Add `--prospective` to the grading command for a date interval carrying these receipts.

An additional reconstruction on the same dates trained four ridge regressions on daily physical error magnitudes. It used the frozen hourly law to translate their daily means to a spread and fitted the probability conversion on five chronological validation blocks with a one-day gap. Overall AUC was 0.660 and Brier was 0.231. June AUC fell to 0.491. The model flagged 38 days above probability 0.50, of which 21 were positive, with mean realized spread +€1.04/MWh. None exceeded 0.65. Daily component RMSE was 1,306 MW for wind, 1,110 MW for solar, 547 MW for load, and 588 MW for thermal availability. [Magnitude calibration](shortage_physical.py)
