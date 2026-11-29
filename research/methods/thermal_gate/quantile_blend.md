# Uncrossed 25 percent V5 volume-quantile blend

Keep ten 6 MW rungs per side. For each UTC product, rank buy limits from highest to lowest and sell limits from lowest to highest. For each side independently, find the source limit that covers each cumulative-volume midpoint `3, 9, …, 57 MW`. Match the pinned V3 midpoint to that exact step of the original untrailed V5 tapered book. Average the two limits with 75 percent V3 and 25 percent V5. Round to the €0.0001/MWh price tick. Reject if a rounded buy touches or exceeds the lowest sell or the book violates an actual brief bound. The capped center translation is scored as a separate fixed control.

The input V5 prices and 9.0–3.6 MW tapered amounts come from already signed untrailed V5 auction books. Its checksum and deadline evidence are verified. The V3 source is the independently sealed accepted native book or native pre-submit shadow when the active book was a trial. November 28 uses the 480-row read-only ledger receipt, after validating the native shape, cap, timing and V5 forecast. The same comparison retains pure V5 with its tapered volumes, rank-2/rank-7 8+2 with its existing crossing fallback, and the original capped €5 center translation on native volume. [Source books and 8+2](mixed_two.py)

Every counterfactual is independently re-cleared on genuinely released curves after stripping the actual own orders and validating official fills, clearing and signed cash. The €5 and €15 cash stresses charge each absolute changed signed MWh relative to native. The matched public comparisons use complete noon-to-noon score releases and the same 24 hourly products. They hold reported settlement and rival orders fixed.

## Preregistered forward windows

At 00:16:26.762 UTC on November 29, 2026, register December 31, 2025–January 11, 2026. The first gate was scheduled at 00:16:30. The December 31 standalone derived book missed its cutoff during collector setup. Its two original source ladders were independently sealed before deadline and the exact rule was fixed before opening. At 00:17:46.786, before outcomes from the original window, add a separate twelve-book-frozen window of January 1–12. Keep the original December 31–January 11 comparison separate and mark December 31 as reconstructed from sealed inputs.

The January 1 book was frozen at 00:17:15.760 UTC with SHA-256 `3f23f55e2f86f83136dfe3eee6ef4a0243301c99f81c940300838ec0ef37b2ce`. Independently compare every saved quote, every native size, source checksum and deadline in the grader.

```sh
SFH_THERMAL_DATA="$THERMAL_DATA" uv run python \
  research/methods/thermal_gate/quantile_blend.py "$PAPERS" --watch 700
SFH_THERMAL_DATA="$THERMAL_DATA" uv run python \
  research/methods/thermal_gate/quantile_blend.py "$PAPERS" --end 2026-01-12
```

[Observer and exact scorer](quantile_blend.py)
