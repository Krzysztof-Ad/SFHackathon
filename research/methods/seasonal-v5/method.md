# Calendar evidence for the original untrailed V5 book

The primary rule uses the 2024 zero-team mean spread for each calendar month and UTC hour. Starting October 1, 2025, estimate each parent's typical position by clock hour from every complete phase-three comparison through D−2. For each candidate delivery day, multiply the parents' past difference in signed positions by the 24 archived hourly spreads and add their historical average execution and signed-feedback cash difference. Choose the complete V5 book if the sum is positive, otherwise native V3. Repeat with 2024 calendar quarters as a fixed sensitivity. The two fixed parents serve as baselines. This transport assumption can fail when price surprises change which team orders fill.

Apply feedback as −0.0187 × candidate net MW × (candidate net MW − actual net MW) to each parent's hourly P&L. Double only that coefficient for the 2× sensitivity. Charge €5 per MWh of absolute hourly exposure change against the comparator separately. Use released final curves only in scoring. Peer comparisons replace our actual noon-to-noon cash on matched full intervals while holding opponents’ scores fixed.

## Evidence

The archive's published 2024 60 MW **trailed** V5 benchmark exceeded native V3 in each quarter by approximately €156k, €750k, €605k and €410k after estimated feedback. A rule trained only on these four signs selects V5 throughout. The exact monthly zero-team cash series for the original untrailed full V5 ladder was unavailable. The expanding rule above uses actual 2024 hourly spreads and the live field's past exposures. [Archive definitions and quarter totals](../../application/v52-thgap-synergy-and-capped-v3.md)

| Full untrailed V5 versus native V3 | 60 MW days | Observed settlement | 1× feedback | 2× feedback | 1× less €5 per changed net MWh |
|---|---:|---:|---:|---:|---:|
| July 31–Feb 16 | 198 | +€592,014 | +€440,307 | +€288,601 | −€385,808 |
| Feb 17–Mar 19 extension | 23 | +€199,438 | +€181,833 | +€164,229 | +€92,754 |

Full V5 lost €156,945 relative to V3 in January and gained €212,291 in the first 19 days of March at 1× feedback. Its February loss was €136,691 over 20 evidenced days. Eight dates, Feb 20–27, lacked the V5 receipt. The underlying 2025–26 forecasts were captured before each auction. The calendar policies were assessed retrospectively. [Monthly parent results](monthly.csv)

| Oct 1–Feb 16, 136 complete days | V5 days | 1× cash | Versus V3 | Versus V5 | Stress versus V3 | Stress versus V5 |
|---|---:|---:|---:|---:|---:|---:|
| Native V3 | 0 | €330,003 | — | −€174,410 | — | −€752,346 |
| Full V5 | 136 | €504,413 | +€174,410 | — | −€403,526 | — |
| Calendar month | 89 | €300,013 | −€29,990 | −€204,400 | −€410,442 | −€401,885 |
| Calendar quarter | 91 | €767,592 | +€437,589 | +€263,179 | +€43,493 | +€79,338 |

The quarter rule selected V5 for every scored Q4 date and V3 throughout Q1. Its first result rested on one switch at New Year. On all 23 later dates both seasonal rules stayed with V3. They earned €68,764 against V5's €250,597 after feedback. Doubling feedback still gave V5 a €164,229 lead over either seasonal rule. These dates show a reversal within Q1 and do not support a calendar-based deployment. [Fixed methods and sensitivities](results.csv)

Across 21 strictly later, complete, reconciled public noon-to-noon intervals, V5 earned €309,771 after estimated feedback, the quarter rule and V3 each earned €77,601, and the published third-place threshold rose €113,252. Across all 154 matched noon intervals, replacing only the team's actual incremental cash would put the quarter rule at €1,943,845 and V5 at €1,942,345 on March 19; either exceeds the observed leader's €1,895,187. Our actual team was sixth with €1,491,525. Both counterfactuals hold the rivals' released scores fixed and retain our actual score on unscored windows. The retrospective score comparison supplies no observation of the field's reaction to a different strategy. [Individual noon intervals](peers.csv)

The primary scorer's overlapping 3,216 V5 hourly gross marks matched an independent exact-curve grader within €0.000001 in total absolute error. For V3 the corresponding total was €1.60. Use the official local prices archive, read-only ledger and gate-captured files to reproduce the study. First run the extension grader with the wider-phase engine directory, ledger, untrailed V5 receipts folder, daily curve folder and extension output Parquet. Then run the calendar scorer with the original V5 scores, ledger, archive prices, board folder, output directory and `--later-scores` pointing at the extension Parquet. [Extension grader](extend.py) · [Calendar scorer](replay.py)
