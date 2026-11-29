# Original V5 in the six evening UTC products

During the December 27 round the observer registered twelve consecutive delivery days, December 29 through January 9. It stored complete V3, V5 and evening-only books 13.33–16.64 seconds before each official deadline. The evening strategy kept the original 360 native V3 order rows for 00:00–17:00 and inserted the original 120 untrailed V5 rows, including tapered rung sizes, for 18:00–23:00 UTC. [Preregistration](../registration.json) · [Recorded books and source hashes](receipt-index.csv)

| Delivery period | Portfolio | Cash | Cash vs V3 | Difference after €5 / €15 per changed net MWh | Worst day vs V3 | Difference after removing best day |
|---|---|---:|---:|---:|---:|---:|
| all | evening | −€1,452 | −€5,337 | −€20,970 / −€52,236 | −€28,442 | −€21,748 |
| all | native | +€3,885 | +€0 | +€0 / +€0 | +€0 | +€0 |
| all | v5 | −€58,779 | −€62,663 | −€122,954 / −€243,536 | −€62,839 | −€99,912 |
| Dec29-Jan3 | evening | −€26,254 | −€1,040 | −€8,321 / −€22,883 | −€15,480 | −€12,704 |
| Dec29-Jan3 | native | −€25,214 | +€0 | +€0 / +€0 | +€0 | +€0 |
| Dec29-Jan3 | v5 | −€37,813 | −€12,599 | −€40,638 / −€96,716 | −€62,839 | −€49,847 |
| Jan4-Jan9 | evening | +€24,802 | −€4,297 | −€12,649 / −€29,353 | −€28,442 | −€20,708 |
| Jan4-Jan9 | native | +€29,099 | +€0 | +€0 / +€0 | +€0 | +€0 |
| Jan4-Jan9 | v5 | −€20,966 | −€50,065 | −€82,316 / −€146,820 | −€60,395 | −€70,733 |

The evening book beat native on 6 of 12 days, changed 3,126.6 net MWh in absolute value and earned −€4,713 relative to the actual team. Its best relative day was 2026-01-07 (+€16,411) and its worst was 2026-01-05 (−€28,442). Relative to full V5, evening earned +€57,327 before stress and +€12,669 / −€76,646 after charging €5 / €15 for each MWh of net exposure changed from full V5. The combined worst-case queue range for the evening book was €0.00. The replay removes and reinserts the officially accepted team book, then clears each alternative against the remaining public curve at published settlement. The settlement response to a different private book remains unobservable. [Daily P&L](daily.csv) · [Split comparisons](summary.csv) · [Hourly fills and source hashes](hourly.parquet)

11 complete public noon-to-noon windows span 2025-12-30 through 2026-01-09. Evening earned −€19,728, native −€16, full V5 −€49,248 and the actual team −€639. aLLMighty aLLMonds earned −€41,635, gex +€47,922 and Els Quantre Fantàstics −€67,946. The third-place threshold moved −€67,946, leaving evening +€48,217 relative to third and +€33,343 after a €5 charge. [Individual public windows](peers.csv)

On January 5, all six V5 gate forecasts called for a positive physical spread, €1.21–€35.00/MWh. All six realised spreads were negative, −€88.16 to −€42.70/MWh. The evening alternative bought 283.5 MWh net while native sold 192.0 MWh, a €28,442 relative loss. [Six gate predictions, spreads and positions](january5.csv)

A single live trial on January 6 used the same six evening products. It earned €6,355.39 against €6,978.65 for the fully reconciled same-round native V3 shadow, a €623.25 difference in favor of native. The difference after an adverse €5 / €15 per changed net MWh was −€1,256.25 / −€2,522.25. The watchdog restored the incumbent. January 7 used ordinary V3. [Official receipt, hourly grade and restoration](../actual_jan06)
