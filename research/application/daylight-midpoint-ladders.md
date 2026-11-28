# Daylight midpoint with native and slope ladders

For the 06:00–17:59 UTC delivery products, cross two centers and two passive ladder spans. The centers are pinned V3 or its equally weighted midpoint with the archived two-stage physical fair value. The spans are native or native multiplied by the same clipped gate utilization slope ratio as the previous study. All four books use native V3 prices outside the window, the same €4.50/MWh near buffer, ten rungs and equal MW per rung. The midpoint is a change in the center. The earlier 20 MW experiment averaged each pair of buy or sell limits and therefore also averaged the near buffer. [Earlier wider study](v3-auction-allocation.md#cross-the-physical-fair-value-with-v3-ladder-widths) · [Replay](../methods/replay_v3_physical_ladders.py)

## Complete-day curve results

The first sample has 15 frozen May 16–31 dates. The later sample has 23 frozen June 1–25 dates. Both exclude mixed incumbent books. We remove our known 20 MW orders, insert each wider book independently and reclear. The scaled scenario expands the inferred 20 MW interior rival steps at unchanged prices. The €5 column shades each quote away by €5/MWh and charges €5 on filled energy. Worst day and the exclusion of the two best paired gain days use scaled-rival gross cash. Gate inputs and quote centers were archived before deadline. The wider factorial was constructed for this replay. Actual rivals and settlement after wider-phase orders may differ. Settlement stays fixed throughout. [Curve rules](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

| Period | Cap | Daylight center and span | Observed rivals gross EUR | Scaled rivals gross EUR | Scaled €5 EUR | Scaled gross worst day EUR | Scaled lift excluding best 2 EUR |
|---|---|---|---:|---:|---:|---:|---:|
| May | 60 | V3 native | 287,038.74 | 252,382.29 | 169,507.85 | −34,491.22 | 0 |
| May | 60 | V3 slope | 295,239.37 | 262,354.79 | 182,249.52 | −32,234.39 | −2,765.64 |
| May | 60 | Midpoint native | 308,613.55 | 273,746.89 | 180,245.80 | −43,999.32 | −5,692.36 |
| May | 60 | Midpoint slope | 315,917.29 | 282,631.03 | 193,150.63 | −44,745.00 | −4,386.67 |
| May | 180 | V3 native | 817,241.92 | 594,839.91 | 395,846.61 | −71,962.24 | 0 |
| May | 180 | V3 slope | 846,541.01 | 611,997.98 | 408,486.57 | −72,445.29 | −13,555.63 |
| May | 180 | Midpoint native | 881,416.60 | 632,481.43 | 418,790.94 | −109,507.55 | −37,868.53 |
| May | 180 | Midpoint slope | 911,893.19 | 662,374.66 | 447,210.35 | −111,776.99 | −32,440.72 |
| June | 60 | V3 native | 102,309.38 | 64,198.22 | 9,015.88 | −30,762.65 | 0 |
| June | 60 | V3 slope | 87,666.82 | 49,659.23 | −7,237.47 | −35,076.45 | −22,551.13 |
| June | 60 | Midpoint native | 210,960.00 | 169,796.78 | 81,102.43 | −22,737.42 | +32,589.18 |
| June | 60 | Midpoint slope | 219,363.14 | 183,611.30 | 87,794.48 | −24,184.05 | +39,479.26 |
| June | 180 | V3 native | 276,755.86 | 4,061.91 | −79,625.54 | −89,886.36 | 0 |
| June | 180 | V3 slope | 234,316.00 | −59,857.46 | −134,451.58 | −108,188.77 | −82,695.12 |
| June | 180 | Midpoint native | 592,831.67 | 318,866.86 | 130,615.31 | −60,410.39 | +92,149.21 |
| June | 180 | Midpoint slope | 631,308.86 | 332,262.21 | 142,752.56 | −68,171.93 | +86,982.78 |

Both midpoint books improve June gross and downside relative to V3. Native midpoint has the smaller worst-day loss at both caps, and at 180 MW it retains more of its lift after the two biggest gains are removed. The slope width adds cash to the midpoint in both matched periods, but its effect depends on the center. Applied to V3 alone it costs €14,539 at 60 MW and €63,919 at 180 MW in June. May midpoint gains disappear under the best-two deletion and worsen both caps’ worst losses. These are 20 MW phase inputs replayed at wider caps. Rank impact remains unmeasured.

## Warm paper observer and plan

The existing wider-phase observer waits for the thermal collector’s checksummed center and gate receipt. It checks the accepted native book in SQLite, the current SDK status and open deadline, and stores the daylight factorial and the other wider-phase comparisons. The capture keeps the exact accepted full V3 order list, accepted revision and payload hash. Separate pure `plan_daylight_orders` accepts the active brief, newer status, checksummed thermal capture path and a full pinned V3 order list from the caller. It returns candidate SDK orders and the unchanged full V3 shadow. The native width is default and `slope_span=True` selects the slope treatment. The planner uses the actual phase caps and preserves the exact original night rows. Local walkthroughs at 60 and 180 MW returned 480 valid orders, 240 exact original night rows, and 480 exact full-book shadow rows. [Read-only planner and capture](../methods/paper_v3_physical_ladders.py)

The supplied native plan must contain the full regular ten-rung book. Record the returned shadow before any future replacement. If the incumbent is already a different live variant, use the pinned V3 plan generated before submission as the shadow source. The warm observer’s accepted-book check covers rounds with the native V3 ladder.

```sh
uv run --locked python research/methods/replay_v3_physical_ladders.py --daylight-midpoint \
  --ledger "$LEDGER" --centers "$CENTERS" --curves "$CURVES"/curves*.parquet
```

For the original comparison, use the `physical-centers` and `physical-curves` folders under `~/.local/state/sfhackathon/research/auction-allocation-20261128/` for May. The `june-centers` and `june-curves` folders hold June. The observer uses the same documented command as the earlier wider comparison. [Observer command](v3-auction-allocation.md#reproduce-the-replay)

[[v3-auction-allocation]] · [[archive-thermal-switch]]
