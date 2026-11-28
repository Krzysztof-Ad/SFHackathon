# Weekly Ridge for auction-cash quote shifts

Register the twelve UTC delivery dates from October 25 through November 5, 2025, for forward paper observation. The first gate is expected at 23:43:00 UTC on November 28, 2026. The original native V3 shadow and the two gate forecasts are frozen with matching round IDs and deadlines. The candidate leaves all volumes and ladder offsets at their 60 MW native settings. It can move the center of each 24-hour product by −€5, €0 or +€5/MWh. A move that would violate a brief price bound falls back to zero. The scheduled window and policy were fixed before the first gate.

## Fixed rule

Remove all accepted rungs from released hourly curves and verify against the official cash, clearing and fills. Independently insert the frozen native V3 grid at −€5, €0 and +€5/MWh. The target is half the cash difference between +€5 and −€5, in EUR per product. Clip training responses at the training sample's 95th percentile of absolute target.

Use seven gate predictors. They are V3 center minus the V5 day-ahead forecast, V5 untrailed physical spread, thermal direct spread, mean of the trailing 24 released hourly spreads, V5 utilization, and the sine and cosine of the UTC product hour. Scale using only the training sample. Ridge regularization is `N / 10` for `N` hourly training observations. Anchor fits seven days apart from July 31. Require 21 complete eligible days and exclude outcomes after D−3 at each fit. Between fits reuse the same coefficients and scaler. Choose the predicted direction only when its magnitude exceeds €30 per hour. Hold native V3 otherwise. The October 25–29 papers use the October 23 fit cutoff of October 20. The October 30–November 5 papers use the October 30 fit cutoff of October 27.

Compare against native V3, static −€5, static +€5 and the original capped V5 adjustment on the same released curves. Show the chronological retrospective out-of-time replay separately. The forward observer uses previously released local labels, stores the predeadline quoted price grid and model and input digests, and later grades that frozen action. A €5/MWh cash charge and three-day paired resampling measure sensitivity. Rival orders and settlement are held fixed.

## Reproduce

Supply local predeadline wide V3 books, the thermal center directory, V5 forward records, and released curves. The script reads the SQLite ledger in read-only mode.

```sh
uv run python research/methods/paper_learned_cash_shift.py \
  --papers "$PAPERS" --centers "$CENTERS" --forecasts "$V5_FORWARD" --curves "$CURVES" \
  --output "$REPLAY" --end 2025-10-16
uv run python research/methods/paper_learned_cash_shift.py \
  --papers "$PAPERS" --centers "$CENTERS" --forecasts "$V5_FORWARD" --curves "$CURVES" \
  --output "$FORWARD" --seconds 1500
```

[Replay and paper observer](../methods/paper_learned_cash_shift.py) · [Official re-clearing procedure](first-wider-phase-grading.md)

## Initial retrospective result

The first trained evaluation dates are August 28–September 9 after 21 eligible days become available on the fixed weekly timetable. The learner earned €33,352.38 versus native €39,070.72, a loss of €5,718.35.

| September 10–October 16 | Cash EUR | Edge to native EUR | Edge excluding best two EUR | €5/MWh cash-charge edge EUR | Worst day EUR |
|---|---:|---:|---:|---:|---:|
| Native V3 | 55,680.19 | 0.00 | 0.00 | 0.00 | −37,547.18 |
| Learned €5 | 41,882.52 | −13,797.67 | −36,880.10 | −27,666.78 | −52,209.36 |
| Capped V5 | 61,132.00 | +5,451.81 | −16,523.46 | −911.42 | −43,769.65 |
| Static −€5 | 52,546.13 | −3,134.06 | −35,436.54 | −9,349.63 | −21,961.16 |
| Static +€5 | 60,525.99 | +4,845.80 | −20,058.39 | −3,338.83 | −53,107.33 |

The learner moved up on 477 of 888 products and down on 191 in this 37-date window. Its three-day paired resampling interval was −€61,907 to +€34,474. All four prices on the retrospective runs are recleared at the same observed settlement. The historical hourly output includes exact cash and volume for each move, the raw target before winsorization and all seven gate features.

### Historical holdout through the day before the prospective window

Extending the uninterrupted retrospective holdout through October 24 adds eight dates. The rolling model has the same fit dates, controls and threshold.

| September 10–October 24 | Cash EUR | Edge to native EUR | Edge excluding best two EUR | €5/MWh cash-charge edge EUR | Worst day EUR |
|---|---:|---:|---:|---:|---:|
| Native V3 | 38,527.15 | 0.00 | 0.00 | 0.00 | −37,547.18 |
| Learned €5 | 18,622.38 | −19,904.76 | −42,987.19 | −37,501.86 | −52,209.36 |
| Capped V5 | 47,739.67 | +9,212.52 | −16,378.31 | +1,371.31 | −43,769.65 |
| Static −€5 | 21,335.23 | −17,191.92 | −49,494.39 | −28,005.46 | −28,961.64 |
| Static +€5 | 56,461.39 | +17,934.24 | −8,237.50 | +11,313.15 | −53,107.33 |

The learned rule recommended an upward translation on 536 and downward on 245 out of 1,080 products. Its daily drawdown was €133,132.59 and its three-day paired resampling interval was −€81,184 to +€39,232.

## Genuine forward capture

The October 23 weekly fit was frozen live at 23:42:14.839 UTC, 15.16 seconds before the deadline, from 82 released training days through October 20. Its SHA-256 is `0ee3bbfa4fcc58c6e2bf5560aa12b02e54d1942f7a785431cbeffd1790074142`. The first prospective book, October 25, froze at 23:43:14.381 UTC, 15.62 seconds before deadline. It moved five products up and three down and kept 16 native. Its SHA-256 is `235c9b6f8c3035b9c097d1718e68e55e2e815b5ba8938576af582f53ee7b3b7f`.

The October 30 fit was frozen at 23:45:47.270 UTC, 12.73 seconds before deadline, from 89 released training days through October 27. Its SHA-256 is `aff0dc20ee0ab396114ea925350956d4d0e5e8f93f7ed744ac8f94a138685af6`. Re-run the observer command with `--score-frozen` in place of `--seconds 1500` to verify every stored model hash, per-hour quote and raw input proof before grading.

### October 25–November 5 results

All 12 registered books froze before deadline, with 11.11–18.95 seconds remaining. The independent verifier matched both weekly model digests, the raw input digests and every frozen per-product quote to the evaluated ladders. There were 142 upward, 58 downward and 88 native decisions over 288 products. Final grading used published settlement and reconstructed clearing for all papers.

| Policy | Cash EUR | Edge to native EUR | Gross edge excluding best two EUR | €5/MWh edge EUR | €5/MWh edge excluding best two EUR | Worst day EUR | Filled MWh |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native V3 | 80,344.34 | 0.00 | 0.00 | 0.00 | 0.00 | −11,000.91 | 5,663.45 |
| Learned €5 | 98,394.92 | +18,050.58 | +2,063.80 | +13,303.75 | −1,176.20 | −15,835.78 | 6,612.81 |
| Capped V5 | 89,622.06 | +9,277.72 | −4,409.77 | +5,865.36 | −6,585.30 | −15,514.80 | 6,345.92 |
| Static −€5 | 54,559.56 | −25,784.78 | −37,917.62 | −29,818.58 | −39,930.73 | −11,703.63 | 6,470.21 |
| Static +€5 | 97,556.98 | +17,212.64 | −187.76 | +16,803.04 | +1,419.47 | −10,993.40 | 5,745.37 |

The learner beat V3 on six dates. October 27 and 29 contributed €8,488.52 and €7,498.26. The learned paired gross three-day interval was +€4,407 to +€34,047 over these twelve dates. The learner led static up by €837.94 gross and trailed by €3,499.29 under the fill charge. Its earlier 45-date holdout lost €19,904.76 against native. The different outcomes and concentration make the forward gross lead insufficient evidence for replacing either price rule.

Artifact SHA-256 digests are `a646f64d1b3f23c27cfae3924f38caa237dc4f3bac62b681b274b35a5908a85e` for the 12-row prospective results, `aee9bbba77d6afa995ba28a9d0404b15903bc894cfc97ea54c03e574255cd154` for the 58 evaluated historical days and `a89861f6498f18fccc9570390f153cd4caee76a069745f2f2f91c244c9a99f08` for the 2,064 dated historical hourly labels including warm-up.
