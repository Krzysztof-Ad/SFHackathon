# First 60 MW auction books

Register the first 12 consecutive delivery days starting at the first open ten-rung, symmetric 60 MW round observed at or after 23:00 UTC on November 28, 2026. Keep failed or missing dates in the scheduled cohort. Daily economics use covered dates, with every comparison paired to native V3 on those same dates.

## Frozen comparisons

- Native V3 retains all accepted limits and 6 MW per rung.
- Directional uses the original V3 prices. When the mean of the latest 24 released hourly spreads and the current gate-only direct spread agree in sign, keep 60 MW on that side and offer 30 MW on the opposite side. In conflict or with incomplete inputs, offer 60 MW on each side.
- Equal offered also uses native V3 prices. When direction confirms, offer 45 MW per side for the same 90 MW total. With conflict or incomplete inputs it offers 60 MW per side.
- Tight 14 retains the native V3 center, €4.50/MWh nearest buffer, ten 6 MW rungs and active price bounds. Its passive distances are `14 × linspace(0, 1, 10)^1.35` EUR/MWh beyond the buffer, compared with 30.5 for V3.
- Daylight midpoint uses the midpoint of V3 and the gate-frozen two-stage physical centers during 06–17 UTC, with native rungs and sizes. Night orders remain the exact accepted V3 book. This comparison requires a matching predeadline read-only physical receipt.

Freeze each book with the server time and current deadline, game and round IDs, accepted revision evidence and payload digest, actual brief caps and price bounds, and the full native shadow. When the center receipt is unavailable near deadline, the fallback uses the same still-open round and its brief to freeze native, tight 14, and the no-confirmation directional and equal-offered controls.

## Released-curve validation

Use the accepted book and all 480 final result rows to check signed fills, prices, order priority, and reported cash. Subtract every accepted step from the released aggregate curves by side and limit price, then insert the accepted book and verify that it recovers the published curves and clearing prices. At prices shared with a rival, require official aggregate fills to lie within the volume that can be allocated under price priority. A synthetic 480-rung overlay on 24 historical organizer curves round-tripped with six partial-fill products and zero fill error. An additional explicit same-price tie recovered an official-style fill of 6 MW within the 2–10 MW feasible range. As a separate check on the official API payload and curve precision, all 240 products in the ten preceding settled 20 MW rounds from July 16–25 passed reinsertion and the maximum fill discrepancy was 0.000545 MW.

Counterfactual points assign equal-price rivals priority and report feasible P&L bounds over orderings at ties. Actual native cash and filled MWh use official data after validation. All counterfactuals fix rival bids and released settlement prices. Report total and worst-day EUR, losses, drawdown, filled MWh, and paired edge after removing the two best edge dates.

## Read-only reproduction

Run the collector with a documented organizer SDK connection before the phase starts. `CENTERS` contains the predeadline physical and spread receipts. `PAPERS` and `OUTPUT` are local directories. `CURVES` contains released organizer Parquets named `curves-YYYY-MM-DD-NEXT-DAY.parquet`. Both scripts use the existing local read-only ledger by default.

```sh
uv run python research/methods/paper_v3_physical_ladders.py --centers "$CENTERS" \
  --output "$PAPERS" --track-first-60 2026-11-28T23:00:00Z --seconds 18000
uv run python research/methods/score_wider_phase.py --papers "$PAPERS" \
  --curves "$CURVES" --output "$OUTPUT" --seconds 7200
```

[Phase rules](../../task/README.md#competition-clock-and-caps) · [Paper observer](../methods/paper_v3_physical_ladders.py) · [Reclear scorer](../methods/score_wider_phase.py)

## Independent replication

The next 12 consecutive 60 MW delivery dates, August 12–23, 2025, form the reserved replication cohort. Register the dates in `replication-60-schedule.json` while the first cohort is still running. The two primary policies are unchanged native V3 and tight 14. Pair each day on the same released curve and report the same EUR and downside measures in a separate output. The existing paper observer continues to capture both policies on the same clock and uses its fallback when the physical input is unavailable. Pass `--schedule "$PAPERS/replication-60-schedule.json"` and a separate `--output` to the local scorer.
