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

## First cohort results

All 12 days from July 31 to August 11, 2025, passed validation. The scorer stripped 5,760 accepted rungs, including four partially filled orders. All published clearing prices reconciled. The maximum gap between the modeled lower allocation and official hourly side fill was 0.000406 MW. The paper books froze 16.63–19.66 seconds before deadline, with a complete physical receipt on every day. The first 480-row acceptance was at 23:00:05.949 UTC on November 28, 2026, and all five first-day papers froze at 23:00:12.257. The first released curve was stored at 23:01:36 and the validated comparison completed at 23:02:10.310 after the scorer's reader accepted the SDK cap key `60.0`. The 12th grade completed at 23:07:11.242.

| Policy | P&L EUR | Edge EUR | Edge excluding best two EUR | Worst day EUR | Drawdown EUR | Loss days | Filled MWh |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native V3 | 133,245.68 | 0.00 | 0.00 | −29,424.44 | 37,352.21 | 2 | 4,834.62 |
| Directional | 147,156.35 | +13,910.67 | −1,350.66 | −17,154.34 | 22,090.88 | 2 | 4,154.03 |
| Equal offered | 107,505.00 | −25,740.68 | −33,245.14 | −23,524.48 | 29,847.74 | 2 | 3,995.20 |
| Tight 14 | 199,799.66 | +66,553.98 | +23,835.83 | −45,606.90 | 55,148.71 | 2 | 7,473.86 |
| Daylight midpoint | 209,909.40 | +76,663.72 | +35,639.61 | −7,840.27 | 9,676.19 | 3 | 5,552.16 |

August 11 is the native, directional, equal-offered and tight-14 worst day. Tight 14 filled additional loss-making volume at 11:00 UTC for a €4,833.34 incremental loss and 14:00 for €3,591.16. The midpoint avoided V3 fills in both products for gains of €6,444.45 and €4,788.20. August 10 is the midpoint's worst day. The midpoint added losses at 10:00–14:00 and earned €1,459.25 in additional cash at 15:00–16:00 for a whole-day gain of €87.50. Equal-price queue ranges did not move the cohort cash totals. The SHA-256 over the 12 locally graded Parquets concatenated in delivery-date order is `a5912f0e8ceecf905bfec95b181d9fcd724c015e626dd8884379547ebdebd722`.

### Three-hour midpoint and tight-span diagnostics

Apply one policy only on 06:00–17:00 UTC hours whose hour modulo four equals the UTC delivery date's ordinal modulo four. All 24 products retain the normal 60 MW per side and ten equal rungs. The other 21 hours use native limits and the model-unavailable fallback is the same full native book.

| Sample | Three-hour policy | Total EUR | Edge EUR | Edge excluding best two EUR | Worst day EUR |
|---|---|---:|---:|---:|---:|
| July 31–August 11, 60 MW | Daylight midpoint | 150,549.92 | +17,304.24 | +4,046.88 | −21,054.60 |
| July 31–August 11, 60 MW | Tight 14 | 141,079.41 | +7,833.73 | +1,022.10 | −34,904.04 |
| June 26–July 7, 20 MW | Daylight midpoint | 55,458.98 | +3,321.58 | −1,202.54 | −20,631.69 |

All four calendar offsets yielded positive first-cohort midpoint equity after excluding their two strongest days, from +€4,046.88 to +€11,987.28. The fixed ordinal midpoint rotation lost €521.22 on August 10 and gained €8,369.84 on August 11. The 20 MW midpoint averaged the physical and V3 limits, including their different buffers. The genuinely submitted June 30 same-size 20 MW trial lost €1,766.90 against its simultaneously frozen V3 shadow, driven by an 08:00 UTC change from a profitable sell to a losing buy. [20 MW exact trial](https://github.com/Krzysztof-Ad/SFHackathon/blob/8fda7a7/research/application/v3-thermal-switch.md#live-check-on-june-30)

The scorer can also validate a single accepted same-size rotating trial. It requires the pinned V3 reference to have been saved before submission and checked against the recorded volumes and all unchanged prices. It strips the actual 480 rows and replays the separately frozen native book. The trial's official P&L remains the reconciliation target for the accepted book.

## Replication results

All 12 August 12–23 books had 480 accepted rows and matching paper and curve data. The paper freeze preceded deadline by 16.07–18.46 seconds. Official fill differences from the queue lower bound were at most 0.000587 MW and queue allocation did not move the aggregate cash bounds. The twelfth comparison completed at 23:13:08.453 UTC. The SHA-256 over the 12 graded Parquets concatenated in delivery-date order is `0023f1c62929c39604157f5aa25bbfc995d939a17d9d063436c64763db0c8ccc`.

| Policy | P&L EUR | Edge EUR | Edge excluding best two EUR | Worst day EUR | Drawdown EUR | Loss days | Filled MWh |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native V3 | 109,181.23 | 0.00 | 0.00 | −9,727.75 | 9,727.75 | 2 | 5,053.38 |
| Directional | 104,480.25 | −4,700.98 | −6,654.47 | −7,774.29 | 7,774.29 | 3 | 4,627.87 |
| Equal offered | 89,416.30 | −19,764.94 | −23,225.70 | −7,606.37 | 7,606.37 | 2 | 4,262.49 |
| Tight 14 | 137,366.19 | +28,184.95 | +1,002.12 | −15,320.33 | 15,320.33 | 4 | 7,496.60 |
| Daylight midpoint | 134,378.28 | +25,197.04 | −10,177.85 | −15,516.67 | 18,287.00 | 5 | 6,046.85 |

Tight 14 led on eight dates by €41,018.93 in total and trailed on four by €12,833.98. Gains on August 15 and August 14 were €19,050.54 and €8,132.30. The largest penalties were €5,592.58 on August 23 and €5,496.56 on August 21. A €5/MWh charge on every filled MWh reduced the full-span replication advantage to €15,968.83 and changed its best-two exclusion to −€9,106.68. In a separate stress we repriced both sides €5/MWh farther away and charged €5/MWh on each resulting fill. Replication edges were +€17,876.02 full span, +€22,005.32 daylight only and −€4,129.30 night only.

| Replication policy | P&L EUR | Edge EUR | Edge excluding best two EUR | Worst day EUR | Filled MWh |
|---|---:|---:|---:|---:|---:|
| Three-hour tight 14 | 120,425.76 | +11,244.53 | −341.15 | −10,887.54 | 5,430.18 |
| Three-hour midpoint | 114,040.40 | +4,859.16 | −6,658.00 | −9,723.10 | 5,330.62 |
| Daylight-only tight 14 | 137,394.66 | +28,213.43 | +5,424.15 | −13,355.36 | 6,229.81 |
| Night-only tight 14 | 109,152.76 | −28.47 | −7,350.38 | −11,692.72 | 6,320.17 |

The daylight block was fixed at 06–17 UTC and the night block used the other 12 products. The block comparison was exploratory on these two cohorts. In the first cohort, daylight-only gained €44,367.92 and night-only gained €22,186.06. In replication, daylight-only gained €22,331.27 after a single €5/MWh cash charge and kept €787.55 after removing the two strongest stressed dates. Night-only lost €6,362.44 with the same charge.

## Separately submitted August 27 midpoint probe

The actual three-hour midpoint book earned €16,397.63 on 409.55 MWh. Exact reinsertion of its same-size pre-submit V3 audit earned €17,249.49 on 427.55 MWh, a difference of −€851.86. Per-product differences were −€2,059.33 at 06 UTC, −€1,004.24 at 10 UTC and +€2,211.70 at 14 UTC. The watchdog restored the incumbent at 23:13:42 UTC. This date sits outside both earlier cohorts. A translated center can preserve native ladder shape, so the scorer uses the explicit writer audit ahead of the generic observer's shape check. The original paper file was preserved. The direct grade is reproducible with `--trial-audit` and a one-date manifest.

## Prospectively registered daylight-only cohort

At 23:14:27.328 UTC on November 28, 2026, register the 12 consecutive delivery dates August 29–September 9, 2025. The first gate opens at 23:14:30 UTC with a 23:15:00 cutoff. The primary comparison replaces every native rung in the inclusive 06–17 UTC hours with the corresponding predeadline tight-14 rung, keeping native V3 rungs in every other hour. Full tight 14 is the second comparison. This deterministic combination uses two books already frozen by the same existing observer. All policies use the same 60 MW per side on all products. `daylight-60-schedule.json` and its grading directory keep this window separate. Mixed live trials use the independently frozen V3 benchmark and the released curve from which all actual rungs were removed. Their market settlement remains the observed settlement for all policies.
