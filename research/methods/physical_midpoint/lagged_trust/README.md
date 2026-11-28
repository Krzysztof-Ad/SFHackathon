# Trusting a physical model after recent relative gains

This preregistered rule compares the uncapped, untrailed V5 physical center with native V3 using the previous five full released delivery-day P&Ls at the same rung widths and size. The window runs from D−8 through D−4, giving the settled comparison time to reach the desk before the next gate. When V5 has the higher total, use V5 with each native limit's displacement capped at €5/MWh. Otherwise use native V3. Every decision covers all 24 hours. [Fixed rule](design.json) · [Registration](precommit.json)

Across 61 retrospective dates, August 8–October 7, this rule earned €223,940, €30,462 ahead of static native V3 and €32,149 below static capped V5. Compared with the cap it protected €7,752 in the 22 daily mean spreads below −€10/MWh and surrendered €29,995 across the 22 above +€10/MWh. In September 1–October 7 alone it finished €16,116 below V3 and €18,255 below the cap. [Historical matched dates](discovery-daily.csv) · [Replay](study.py)

## Twelve prospective October decisions

All 12 choices for October 14–25 were saved with complete prior inputs and separately verified against the original gate books. The server confirmed the chosen orders 15.11–17.16 seconds before the deadlines. The selector chose capped V5 on 6 dates and native V3 on 6. The fixed-settlement comparisons use the original limits and the same realised curve and settlement in each hour. [Open-round receipts and orders](receipts/) · [Input fingerprints](receipt-index.csv) · [Released daily cash and prior signals](forward-daily.csv)

| Policy | Total cash | Filled MWh | Worst day | Maximum drawdown | Adaptive gain over policy | Days better / unchanged / worse | Gain ex best two |
|---|---:|---:|---:|---:|---:|---:|---:|
| Adaptive | −€50,621 | 4,359.9 | −€18,645 | €62,542 | +€0 | 0 / 12 / 0 | +€0 |
| Always native V3 | −€38,982 | 3,973.2 | −€18,645 | €50,904 | −€11,639 | 3 / 6 / 3 | −€23,022 |
| Always capped V5 | −€46,303 | 4,401.9 | −€18,984 | €62,760 | −€4,317 | 3 / 6 / 3 | −€19,732 |
| Always uncapped physical V5 | −€28,290 | 9,301.7 | −€48,688 | €133,673 | −€22,331 | 6 / 0 / 6 | −€101,473 |
| Inverted selector | −€34,665 | 4,015.2 | −€18,984 | €59,949 | −€15,956 | 6 / 0 / 6 | −€31,370 |

First and second six-day gains were −€11,644 and +€5 versus native, and +€10,204 and −€14,521 versus static capped V5. The 6 realised selloff dates, defined before evaluation as average spread below −€10/MWh, contributed −€8,827 versus native and +€16,967 versus the cap. [Risk and paired comparisons](forward-summary.csv) · [Grading logic](grade.py)
