# Ladder power and front-loading at the native 60 MW buffer

The previous 180 MW experiment includes a 60 MW section with 164 matched dates through January 12. Its higher-power setting is 1.65. On that sample, compared with its native book, the equal span-14 setting gained €242,765 after its feedback sensitivity and €58,135 after its €5 incremental fill charge. At the original span 30.50, front-loading gained €91,346 and €3,565 respectively, and power 1.65 gained €52,208 and €6,526. That experiment covers an earlier set of dates and a different power grid.

This replay holds the sealed V3 forecast center and €4.50/MWh buffer fixed. At passive spans €30.50, €22 and €14, test equal 6 MW volume at powers 1.35, 1.50 and 1.80, and the original V5 front taper at power 1.35. The taper offers `9.0, 8.4, 7.8, 6.9, 6.0, 5.4, 4.8, 4.2, 3.9, 3.6 MW` from the highest-priority to lowest-priority rung on both sides. All twelve books have 60 MW each side and use ten rungs. Raising power brings the interior quotes closer to fair while preserving the nearest and furthest offsets. Front-loading changes the quantities only. [Pinned replay and input proof](buffer_span.md)

The 57 matched delivery dates are December 14, 2025 through February 9, 2026. January 24 lacks a proven accepted native book in the ledger. Each candidate is recleared on the same observed rival curves. Every actual 480-order book was stripped and reinserted and its settlement cash reconciled. The three equal-size power-1.35 controls exactly match all 3,384 common hourly span rows in the independently computed buffer/span replay.

## Fixed chronological comparisons

Feedback uses €0.01843/MWh per signed MW of counterfactual change relative to actual exposure. S5 and S15 deduct charges on each alternative's gross filled MWh before taking its paired difference against the same-span equal power-1.35 control. The CSV includes base comparisons, half and double feedback, and changed-position charge and volume.

| Recent Dec 14–Feb 9 | Span | Feedback edge vs native EUR | Feedback edge vs same span EUR | Same-span edge at double feedback EUR | Same-span S5 edge EUR | Same-span S15 edge EUR | Same-span feedback excluding best two EUR | Worst gross day EUR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Equal power 1.35 | 30.50 | 0 | 0 | 0 | 0 | 0 | 0 | −25,400 |
| Equal power 1.35 | 22 | +22,954 | 0 | 0 | 0 | 0 | 0 | −31,638 |
| Equal power 1.35 | 14 | +47,024 | 0 | 0 | 0 | 0 | 0 | −41,436 |
| Equal power 1.50 | 14 | +49,722 | +2,698 | +1,862 | −3,093 | −14,674 | −1,549 | −42,928 |
| Equal power 1.80 | 14 | +53,588 | +6,564 | +4,213 | −8,611 | −38,962 | −2,709 | −44,062 |
| Front taper | 14 | +65,119 | +18,095 | +14,120 | −4,429 | −49,477 | +6,063 | −45,207 |
| Equal power 1.80 | 22 | +36,999 | +14,044 | +11,592 | −5,189 | −43,657 | +3,162 | −35,862 |
| Front taper | 22 | +44,684 | +21,730 | +17,594 | −6,724 | −63,632 | +7,937 | −37,339 |
| Front taper | 30.50 | +25,953 | +25,953 | +22,368 | −4,831 | −66,399 | +10,829 | −31,987 |

All nine power or taper overlays lose the €5 and €15 comparisons against their same-span controls across the recent window. All nine also lose S5 over the February 1–9 dates. At span 14, front loading's feedback edge over the equal control was +€14,814.55 in late December, +€1,990.61 in January and +€1,289.39 in the nine February dates. Each of the three same-span February gross leader settings still trailed native under feedback. The front-loaded span-14 book had the largest recent raw and feedback gains, with €79,690.91 raw and €65,118.58 feedback over native. It paid for 4,504.75 additional changed signed MWh versus the equal span-14 control. Neither a higher power nor the front taper dominates the simpler equal-size span adjustment.

The local hourly artifact SHA-256 is `0b47999553e8af00b56bd5bf9ce7684e8e56dd7c65526837188a978a5bc2197a`. Reproduce with `SFH_THERMAL_DATA="$THERMAL_DATA" "$PINNED_PYTHON" research/methods/thermal_gate/power_frontload.py "$OUTPUT"`. The script checks the pinned V3 strategy digest.

[Exact replay](power_frontload.py) · [Full chronological sensitivity CSV](power-frontload/summary.csv)
