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
