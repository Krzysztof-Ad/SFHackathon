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

## Historical replay

The historical evaluation covers all 153 consecutive calendar days through December 30. November 28 was restored from its accepted native ledger evidence. All 74 consecutive scoreboard changes ending October 1–December 13 reconciled to our official cash within €3.

| Delivery window | Native EUR | 25% blend EUR | Standalone V5 EUR | 8+2 EUR | Capped €5 EUR | 25% edge excluding best two EUR | 25% €5/MWh edge EUR | 25% €15/MWh edge EUR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Jul 31–Sep 30, 62 dates | 353,708.63 | 448,587.47 | 662,230.70 | 374,941.95 | 423,508.31 | +58,943.54 | +38,235.20 | −75,052.08 |
| Oct 1–Dec 13, 74 dates | 126,952.27 | 211,300.56 | 468,736.44 | 138,458.94 | 176,684.84 | +42,817.10 | +7,823.21 | −145,226.94 |
| Dec 14–30, 17 dates | 38,286.05 | 62,561.99 | 150,691.00 | 41,253.67 | 56,189.44 | +7,551.19 | +8,257.54 | −23,779.25 |

The worst blend day was −€30,613.75 early, −€46,457.66 in the middle window, and −€12,350.86 recently. Their native equivalents were −€29,424.44, −€37,547.18 and −€15,196.08. Removing two best days after charging €5 gives +€5,093.32, −€31,427.98 and −€6,055.46 across those windows.

| Matched public releases | Native | 25% blend | Standalone V5 | 8+2 | Capped €5 | gex | aLLMighty aLLMonds | Els Quantre Fantàstics |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 74 ending Oct 1–Dec 13 | 145,468.42 | 234,610.62 | 513,783.39 | 157,669.40 | 200,740.85 | 553,112.65 | 272,143.00 | 353,091.20 |
| 17 ending Dec 14–30 | 40,572.31 | 63,820.15 | 143,655.29 | 43,497.06 | 57,770.95 | 210,189.83 | 172,725.84 | 222,642.63 |
| 11 ending Jan 2–12, predeadline books | 90,091.17 | 78,111.58 | 24,007.75 | 98,179.02 | 85,168.24 | −45,124.75 | −174,576.52 | −122,454.18 |

The blend trailed the three named actual returns by €318,502.02, €37,532.38 and €118,480.57 respectively during the 74-window comparison. The 17 later gaps were €146,369.68, €108,905.69 and €158,822.47. In the actual January peer comparison native V3 already exceeded all three aggregate changes.

## Prospectively frozen January comparison

All 12 January 1–12 derived books were stored 14.24–17.14 seconds before cutoff. The exact regrade independently confirmed every 480-row quote grid. When the accepted ledger was the first available native proof, the regrade validated that immutable digest as well as the later independently sealed native quote grid. In the original December 31–January 11 window the only reconstructed book is December 31. Its signed V5 source froze at 00:16:44.651 UTC before its 00:17:00 deadline.

| Jan 1–12 exact frozen books | Total EUR | Edge EUR | Edge excluding best two EUR | €5/MWh edge EUR | €15/MWh edge EUR | Changed signed MWh |
|---|---:|---:|---:|---:|---:|---:|
| Native V3 | 89,895.98 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 25% blend | 76,755.05 | −13,140.92 | −30,626.09 | −28,075.79 | −57,945.52 | 2,986.97 |
| Standalone V5 | 21,434.03 | −68,461.94 | −133,527.28 | −127,881.09 | −246,719.38 | 11,883.83 |
| 8+2 | 98,037.42 | +8,141.45 | +3,357.07 | +6,250.55 | +2,468.75 | 378.18 |
| Capped €5 | 84,164.27 | −5,731.71 | −20,352.81 | −17,304.96 | −40,451.47 | 2,314.65 |

The blend's January worst day was −€19,248.49 versus native −€25,362.55. In the original December 31–January 11 window, blend gross edge was −€1,897.94, and €5/MWh edge was −€17,004.80. The 8+2 results in that same window were +€8,120.14 and +€6,200.14. The positive blend retrospective result failed the independent gross and stressed prospective grades.

The original and all-books-frozen hourly results have SHA-256 digests `a01762252b546e9b9ca37e55468ae2c1cac1130183958fd95263887e66720a9b` and `a5f89bf6e5f488ee187e0727ac9b21c3785498d46cbeeab50e091f166cfdda00`. The isolated executable matched nine exact historical and sealed live-gate order books, including the December 31 and January 14 model artifacts. It was staged as a bounded release. [Trial source](https://github.com/Krzysztof-Ad/SFHackathon/commit/4d5a531624f726c23820708f53d68ba9e2ab1f6f)
