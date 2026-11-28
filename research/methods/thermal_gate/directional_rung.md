# Changing one native 6 MW rung to test directional exposure

Each 60 MW V3 book has ten 6 MW rows per side and product. The marketable comparison replaces the least competitive price on one side with the inclusive auction bound for that side. It preserves all quantities, overnight rows for time-limited policies, and the full opposite ladder. Native, always-buy, always-sell, 06–17 UTC buys, signed V5 physical-spread direction, morning buys with afternoon sells, and the opposite schedule use exactly the same residual market. The morning covers 06–11 and the afternoon 12–17 UTC inclusive. The sign rule buys when the original predeadline pure physical spread is positive and sells otherwise. Every actual submitted order is first removed and reinserted to verify official clearing and gross fills. The original native book comes from the pre-submission shadow on trial dates. The pinned V3 order validator accepted all 480 rows of each variant unchanged in an offline October 15 walk-through. [Marketable schedules and grader](outer_rung.py) · [Timing and order constraints](../../../task/order-operations.md)

| Incremental cash over same-size V3 | July 31–Aug 25, 26 days | Aug 26–Sept 9, 15 days | Sept 10–Oct 15, 36 days |
| --- | ---: | ---: | ---: |
| Always marketable buy | +€46,998 | −€6,585 | +€9,974 |
| Always marketable sell | −€49,455 | +€6,638 | −€10,854 |
| Daylight marketable buy | +€40,093 | −€8,553 | +€8,751 |
| Direction from V5 physical spread | +€51,028 | −€3,579 | +€12,990 |
| Morning buy, afternoon sell | −€3,315 | −€712 | +€7,992 |
| Morning sell, afternoon buy | +€1,207 | +€1,426 | −€8,075 |

In the later 36 days, the morning-long/afternoon-short schedule had 24 winning days, a +€472 median edge, +€4,188 excluding its best day and −€36,772 worst absolute daily cash versus −€37,547 native. From September 10–30 the morning leg gained €11,453 while the afternoon lost €10,056. For October 1–15 the morning lost €3,113 and the afternoon gained €9,708. The schedule earned +€6,595 in October, when ten of the 15 days won. Aggregate public standings can suggest a trading pattern but do not provide another participant’s order book, fills or inventory.

In the later block, both team sides filled in 153 of the 432 active hours. Incremental net exposure ranged from zero to 6 MW. The rule changed the clearing price in 49 hours, by €0.04/MWh on average across active hours and at most €1.60/MWh. Repricing the changed portfolio at its new entry cost reduced the incremental result by €156. The added 2,512 absolute MWh earned €3.18 per incremental MWh. Deducting €5 per incremental absolute MWh leaves −€4,565. A separate settlement-feedback sensitivity reduces the realized price by €1 or €5 for each extra 6 MW of net long exposure and raises it symmetrically for additional shorts. Applying that changed realized price to the alternative’s **entire** new net position gives +€5,369 or −€5,122. These slopes are scenarios. Competition mechanics leave their actual size undisclosed.

## Executable morning bid

The separate no-cross rule trades only at 06–11 UTC when the frozen V5 pure physical spread exceeds €5/MWh. It moves the least competitive 6 MW bid toward `DA forecast + physical spread − €5`, capped at the smaller of auction cap and the native best sell minus €0.0001. The final limit cannot fall below the original bid. All arithmetic uses four-decimal ticks. The comparison includes a matched reverse control that lowers the outer sell by the identical number of ticks on the same qualifying hours, while keeping it strictly above the best buy. Unconditional marketable morning bids and sells cover the identical six-hour time range. [Limited bid and paired grader](morning_limit.py)

| Change over native | Discovery | Check | Later | Oct 1–15 within later |
| --- | ---: | ---: | ---: | ---: |
| Threshold and price-limited buy | +€16,047 | +€1,748 | +€574 | −€3,389 |
| Reverse no-cross control | −€5,734 | −€1,294 | −€612 | +€402 |
| Unconditional morning market buy | +€18,988 | −€4,687 | +€8,340 | −€3,113 |
| Unconditional morning market sell | −€19,898 | +€5,292 | −€8,486 | +€3,126 |

The 77 days returned +€18,369 versus native for the limited bid, of which 87% came from the first 26 days. In the later test 131 morning bids changed price and 96 changed filled volume, adding 567 net MWh. Opposite sides never filled together. The best-removed later edge was −€1,618. Deducting €5/MWh on the incremental exposure left −€2,261. A €1/6 MW adverse whole-portfolio settlement response left −€1,612. The check period's best-removed result was −€2,083. Compared with aggressive buys on just the qualifying products, the price limit itself cost €4,220 in discovery, added €778 in the check and cost €997 later.

Both studies registered October 23–November 3 before the first eligible round. The broad schedule registered at 23:40:51.160 UTC on November 28, with morning-buy/afternoon-sell primary and its reverse as placebo. The limited rule registered at 23:41:54.495 UTC. The October 23 native limits, order constraints, V5 forecast file hash and spread signs were subsequently sealed at 23:42:14.657 UTC. The limited rule and these signed inputs uniquely determine its orders. Run `outer_rung.py watch` to preserve raw books, `outer_rung.py grade` and `morning_limit.py grade` to score the independent window, or `replay` for the dated reconstruction. Local outputs are under `$SFH_THERMAL_DATA/marketable-rung` and `$SFH_THERMAL_DATA/morning-limit`.

## Twelve registered 60 MW results

All October 23–November 3 inputs were sealed in 12 distinct open rounds. The narrowest verified server margin was 11.864 seconds. Native V3 earned €24,734.01. The primary morning-buy/afternoon-sell profile earned €28,876.32, adding €4,142.31 on seven winning dates, or €1,187.52 after removing its best date. Its €5 per incremental MWh stress was −€100.54. The reversed schedule earned €21,241.56. Always marketable buy earned €42,586.73 and the signed V5 physical rule earned €41,930.24. These last two had the largest gains in the registered cohort. The outright buy gained €17,852.72 in six winning dates, compared with €17,196.23 for the forecast-driven direction in seven.

The no-cross precision bid earned €28,750.92, €4,016.91 more than native. Excluding the best day left €2,093.98. Its €5 and €15 adverse incremental-MWh scenarios left positive €3,213.20 and €1,605.78. The unconditional morning marketable buy earned €29,070.84 and the matched reverse precision rule earned €24,761.67. These compare our own executable books. A competitor comparison requires public score changes aligned to the identical 12:00-to-12:00 release windows. The hourly paired cash, volume and price arrays are in the two private `prospective.parquet` outputs described above.

[Independent November replication](morning_limit_replication.md)
