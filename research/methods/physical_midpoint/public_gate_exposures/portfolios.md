# Executable public-exposure portfolios

A portfolio issues a single marketable row in each nonzero hourly position. A positive signed estimate buys at the round's price cap and a negative one sells at the floor. The quantity is the absolute signed estimate, rounded to four decimal MW. The model's cash intercept contributes no MWh and no EUR. The top-three composite takes the median across their three hourly signed estimates. Each is a separate portfolio. A second policy retains every V3 rung and translates all limits by €2.50/MWh when the median exposure exceeds our estimated exposure by more than 12 MW, and by −€2.50 when the gap is below −12 MW. All other hours use native V3. The reverse comparator changes the sign of that adjustment. [Portfolio construction and re-clearing](portfolio.py) · [Hybrid rule and controls](hybrid.py)

For each hour, remove our full actually accepted book from the official auction curve. Reinsert it and require the published uniform price and official fills to lie within rounding and queue tolerance. Insert each of the five single-row or three 480-rung books separately, holding other teams' bids and published settlement fixed. The public peer cash for the matching noon-to-noon windows stays at each team's actual published score change. Our actual cash from the same hourly records reconciles to each public mark within €0.20. [Hourly portfolios and clearing prices](october-portfolios/hourly.parquet) · [Hourly V3 and hybrid books](october-hybrid/hourly.parquet)

## October 1–16 public releases

The strongest marketable proxy earned €56,148. The smallest actual gain of the three leading teams was €75,455. The median proxy earned −€7,721. Differences in daily public P&L that the fitted model absorbed into its intercept cannot be earned by submitting a constant. All intended single-row quantities fully executed. Across the median book the largest upward change from actual clearing was €6.72/MWh and the largest downward change was €5.29/MWh. [All 16 matched windows](october-portfolios/window-cash.csv) · [Cash against every public team](october-portfolios/summary.csv)

| Portfolio or actual reference | 16-window cash |
|---|---:|
| Actual aLLMighty aLLMonds | +€115,393 |
| Actual gex | +€178,839 |
| Actual Els Quantre Fantàstics | +€75,455 |
| Actual 2Good2BeTrue | −€40,649 |
| aLLMighty-equivalent marketable book | +€56,148 |
| gex-equivalent marketable book | −€10,752 |
| Els-equivalent marketable book | −€47,451 |
| Own-equivalent marketable book | +€20,972 |
| Hourly top-three median | −€7,721 |
| Native V3 at identical size | −€44,128 |
| V3 plus conditional €2.50 price displacement | −€45,223 |
| V3 plus reverse displacement | −€39,655 |

The hybrid lost €1,094 versus native and €4,574 versus actual team cash. It beat native in seven windows and fell behind in nine. The reverse policy was €5,568 ahead of the hybrid. The October 9 live tight-width trial explains the €3,480 between actual and native V3. [Paired hybrid cash](october-hybrid/window-cash.csv) · [Hybrid and both controls](october-hybrid/summary.csv)

## Later evidence

The signed exposure estimates themselves were saved against open-round server timestamps starting October 29. The deterministic marketable translation and hybrid rule were defined afterward, on November 4 and November 6 respectively. Genuine full-order comparisons for both run from November 6 noon through November 18 noon, comprising the twelve release endpoints November 7–18. Both halves of each window have original book fingerprints and server receipts. [Marketable portfolio registration](portfolio-registration.json) · [Exact marketable design](portfolio-design.json) · [Hybrid registration in its first gate receipt](first-hybrid-receipt.json) · [Hybrid design](hybrid-design.json)

The completed twelve fresh windows favored the hybrid over native V3 by €4,639, while Els Quantre Fantàstics earned €62,736 more than the hybrid. The hourly median finished €95,653 below Els. Every candidate missed the all-three qualification. [All registered results, turnover stress and original order receipts](registered-portfolios/README.md)
