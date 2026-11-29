# Large native V3 spread forecasts

V3 predicts the hourly settlement spread by averaging its Ridge and histogram-gradient-boosted spread heads. Positive forecasts favor buys. The native quote center also contains the separate DA forecast. An accepted center alone does not identify either component. This study uses strict thresholds on the spread head and measures the realised spread at official clearing, native position and the incremental P&L of a specific 6 MW fill. [Pinned forecast implementation](https://github.com/Krzysztof-Ad/SFHackathon/blob/f0b3bba/src/strategy.py)

## Historical archive

We fit pinned V3 once at the January 1, 2024 gate and evaluated the 8,772 released hourly archive labels using all legally visible D−1 data. On 3,398 calls above an absolute forecast of €15/MWh, the directional hit rate was 62.65% and the average signed spread was €15.98/MWh. The 1,330 buy calls averaged €15.51 and hit 62.86%. The 2,068 sells averaged €16.29 and hit 62.52%. Above €12, 4,284 calls averaged €14.22 and hit 61.65%. The recomputed spread head agreed within 2.2×10⁻¹⁴ with the earlier independently saved native fair minus native DA. The original archive supplies the outcome labels. [Pinned reconstruction](large_spread_forecasts.py)

Two researchers' archive results differ because their fits and available histories differ. The 365 complete days below use **identical 8,760 labels**. The stale version masks realised spread and physical labels from D−2 noon onward while retaining prior DA. The fresh version allows D−1 released morning outcomes.

| Context and refit cadence | >€15 buy / sell calls | Hit | Signed EUR/MWh |
|---|---:|---:|---:|
| Fresh, January fit | 1,327 / 2,068 | 62.62% | €15.96 |
| Fresh, January and July fits | 1,261 / 1,895 | 62.29% | €16.18 |
| Stale, January fit | 563 / 2,446 | 59.06% | €11.52 |
| Stale, January and July fits | 320 / 2,569 | 57.60% | €10.36 |

Masking the realised features explains most of the difference and substantially increases the share of sell calls. The final partial date accounts for just €0.03/MWh of the January/fresh estimate. [Factorial comparison](large_spread_archive_comparison.csv) · [Source](large_spread_archive_comparison.py)

## Broader live reconstruction

On 249 completed nontrial 60 MW books from Aug 1, 2025 through Apr 14, 2026 we matched monthly reconstructed spread forecasts to 5,976 official hourly results. The original Aug 1–Jan 22 forecast file came from the preceding stale-input study. Later months use the same monthly refit and exclude D−1 from the price context. All labels consumed by prediction precede the current noon gate. This approximation uses full D−2 outcomes and monthly fits; exact native caches and daily fits can produce different classifications. A separate daily reconstruction below verifies the combined quote center before admitting either head.

| Sample and absolute threshold | Calls / hours | Direction hit | Signed EUR/MWh assuming one MWh clears | Actual extra net MWh | Gain after feedback | Feedback less €5/changed net MWh |
|---|---:|---:|---:|---:|---:|---:|
| All, >€12 | 2,213 / 5,976 | 57.3% | €8.83 | 12,524 | €101,998 | €39,379 |
| All, >€15 | 1,673 / 5,976 | 59.1% | €10.79 | 9,375 | €94,561 | €47,684 |
| March 1–April 14, >€12 | 638 / 1,080 | 53.8% | €0.69 | 3,563 | €3,291 | −€14,523 |
| March 1–April 14, >€15 | 525 / 1,080 | 54.7% | €2.08 | 2,917 | €6,808 | −€7,774 |

On a qualifying hour, move the outermost 6 MW rung on the forecast side to the brief's price bound and preserve the other nineteen rungs. The original books have ten 6 MW rungs per side. After removing our actual book, reinsert it and reproduce official fills and clearing before pricing the candidate. The 1× feedback adjustment is −0.0187 × candidate net × change in net. The €5 sensitivity charges absolute changed net exposure. Treat opponents as fixed. At >€15, March–April incremental fills changed on 489 of 525 hours, earning €8,689 before feedback (€2.98 per changed MWh). Native already held the forecast direction on 470 hours, including 36 at its 60 MW cap. It was flat on 47 and opposite on eight. The unchanged-clearing directional EV of the flat subset was €8.30/MWh. Most of the candidate overlay increased already aligned exposure. [Exact re-clear and scoring code](large_spread_execution.py)

The March–April >€15 proxy forecast averaged €23.56/MWh in absolute value. It called 524 sells and one buy. March's 333 qualifying calls hit 49.2% and averaged −€0.92/MWh; all 192 April calls were sells, hitting 64.1% and averaging €7.27/MWh. In contrast, 415 buy calls and 442 sell calls in the original Aug–Jan 15 sample hit 66.3% and 57.5%, averaging €21.32 and €12.43. That cohort's incremental gain after feedback and €5 stress was €51,822. Jan 16–22 added €11,386; Jan 23–Apr 14 lost €15,524. [Month, side, actual fills and best-two-day sensitivity](large_spread_results.csv)

## Verified native heads on 39 March and April days

The daily reconstruction recovered all 24 officially accepted native hourly midpoints to €0.000051/MWh on **39 of 45 days**, comprising 28 March days and 11 of the first 14 April days. It uses the pinned daily fit, the prior release cutoff at D−2 noon, the historical commodity vintage and the current round's captured outlook and forecast revisions. Six dates failed the agreed check and were excluded. The separate heads were reconstructed after the fact; the original centers and orders were accepted live. On the same 936 hours, the monthly proxy and the verified head agreed on whether to qualify and which side on 78.7% of >€15 decisions, with €5.61/MWh mean absolute spread-head disagreement. [Coverage by date](large_spread_head_coverage.csv) · [Model agreement](large_spread_verified_agreement.csv) · [Original component recovery source](https://github.com/Krzysztof-Ad/SFHackathon/blob/a1955349530a136667cc40fd406228670e5938a3/research/methods/physical_midpoint/premium25/components.py)

| Verified native threshold | Calls | Buy / sell | Direction hit | Signed spread EUR/MWh | Actual incremental MWh | Gross overlay gain | After feedback | Feedback less €5/changed MWh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| >€12 | 488 of 936 | 12 / 476 | 53.48% | €1.17 | 2,698 | €3,247 | €1,313 | −€12,174 |
| >€15 | 409 of 936 | 6 / 403 | 53.55% | €1.63 | 2,224 | €3,848 | €2,160 | −€8,958 |

The >€15 calls averaged €23.12/MWh in forecast magnitude. The six buys hit 50% and averaged −€12.33/MWh. The 403 sells averaged +€1.84/MWh. At the same threshold, the March slice averaged +€0.71/MWh and April +€3.56/MWh. Native already held the forecast side in **399 of 409** hours (97.6%), with mean signed exposure 36.73 MW. It reached the 60 MW cap in 34 hours. Seven were flat and three held the opposite side. The seven flat calls had a hypothetical average signed spread of €46.36, too few to establish an edge. The moved rung changed fills in 375 hours. Its gain was €1.73 per incremental MWh before feedback. Removing the two best delivery days left a €12,406 loss after feedback. These observations do not support a 70% hit rate or €26/MWh expected gain in the current field. [Results by month, threshold and side](large_spread_verified_results.csv) · [Verification wrapper](large_spread_verify_heads.py) · [Incremental score](large_spread_verified_score.py)

To reproduce, use the f0b3bba release environment for the 2024 and monthly forecast generators, the dated January/July archive heads for the two-by-two comparison, and the source-linked component recovery for the 39 matched live books. The grading scripts take the read-only team ledger, archived curves, file paths and output destinations as command-line arguments. The original forecast Parquet and its reconstruction are documented in the earlier [stale-input replay](failures.md#refreshing-the-previous-days-inputs). Private orders, gate snapshots and model files remain local.
