# Can the morning scoreboard tell us when to trade full V5?

At 60 MW the field-and-forecast model earned **€461,833** on 103 walk-forward delivery days, €110,660 more than pinned V3 and €88,336 less than always trading original full V5. The strongest predictions were poorly calibrated. V5 won on 12 of 25 days for which the forecast exceeded 60%. A constant probability learned from earlier days scored better on squared probability error. [Registered rule](protocol.md) · [Daily predictions and cash](historical.csv)

| Delivery-day comparison | Days | Native V3 | Full V5 | Switch | V5 after €5 stress | Switch after €5 stress |
|---|---:|---:|---:|---:|---:|---:|
| November 4–February 16, walk-forward | 103 | €351,173 | €550,169 | €461,833 | €107,201 | €124,555 |
| January 17–February 16, latest historical block | 29 | €77,145 | −€59,888 | −€78,085 | −€168,261 | −€177,789 |
| March 1–3, decisions recorded before deadline | 3 | €93,209 | €192,903 | €93,209 | €180,194 | €93,209 |

The walk-forward switch selected V5 on 76 days and chose the winning strategy on 55 of 103. Always choosing V5 was correct on 58. Brier error was 0.2545 for the switch and 0.2485 for its expanding base rate. Peak-to-trough loss on gross daily cash was €198,358 for the switch, €198,514 for full V5 and €36,080 for V3. Our stress subtracts €5 for each absolute MWh difference in signed hourly position from native V3. Native incurs zero incremental charge by definition. [Cash, drawdown and calibration by block](summary.csv)

**How long did one model keep winning?** Where both neighboring days were observed, the median V5-winning run lasted one delivery day. Of 27 complete V5 runs, 11 reached two days and four reached three. Their mean length was 1.78 days and the longest was nine. For the 28 complete V3 runs the mean was 1.54, median one, maximum four, and two reached three days. These runs describe the realized relative cash of the two models. The switch picked the winner on 30 of the 58 days that changed winner versus the immediately preceding observed calendar day. A long V5-winning run was uncommon even when V5 had just taken the lead. [Runs with boundary flags](runs.csv) · [Transition score](summary.csv)

**Where is the field signal?** On 37 matched noon windows when at least 14 of 20 rivals gained, full V5 earned €477,196, the switch €366,571 and V3 €178,034. On 22 windows with at least 14 losers, they earned −€411,286, −€359,611 and −€74,433, respectively. These windows describe field strength *after* release. Over all 100 windows, native V3 earned €353,116, full V5 €589,215 and the switch €510,516. The actual top-three cohort earned €28,139 (aLLMighty), €481,818 (gex) and €512,700 (Els). Official team cash reconciled to the published scoreboard. Each comparison includes 12 hours from each of two adjacent delivery choices. [Hourly choices aligned to complete public noon releases](noon.csv)

**New gates.** We registered four delivery dates. February 28 has no selector receipt because the expected native archive missed that gate. The original V5 book and the official native acceptance survived, so both fixed cash amounts are listed for that day. We exclude it from all prospective switch metrics. At the next three gates, V5 probabilities were 47.2%, 48.5% and 49.9%, versus a constant 55.5%. The selected book was native each day. It missed €46,992 and €65,642 versus V5 on March 1 and 2, then saved €12,940 on March 3. Across the two complete public noon windows, actual/native earned €90,907, full V5 €188,476, and each of the three leaders earned €193,329. Three grades establish how the fixed choices performed over these dates and give limited information about future calibration. [Time-stamped 480-quote books](forward/) · [Daily results](forward-daily.csv) · [Matched public releases](forward-noon.csv)

## Evidence and reproduction

The rule uses rival breadth over three consecutive noon windows ending D−2, three named leaders' latest gain indicators and the original V5 gate forecast's daily mean physical spread. The fitted inputs and coefficients use only complete labeled delivery days through D−3. The three leaders were the top three in the September 28 starting snapshot. Forecasts for the four registered dates froze training at February 16. The historical assessment starts in 2025 and ends in 2026. January 24 lacks a complete official result in the ledger. January 28 lacks the original frozen V5 book. Neither enters a comparison or bridges a run. [Protocol committed before score inspection](https://github.com/Krzysztof-Ad/SFHackathon/blob/7727853c3c510fd7e8d1a1f65e437d5f7114e0ef/research/methods/full-v5-field/protocol.md) · [Missing deliveries](hours.gaps.json)

Original V5 uses ten tapered rungs per side with the physical forecast and no trailing adjustment. The scorer removes our actual orders from each published curve and validates reinsertion before clearing the alternative. Native uses the actual pinned book with an independently frozen shadow for intervening trials. The calculation holds competing orders and published hourly settlement fixed. All matched V5 queue cash bounds differ by less than €0.01. Results concern 60 MW per side. [Frozen-book grader](../grade_frozen_physical_book.py) · [Auction engine](https://github.com/Krzysztof-Ad/SFHackathon/blob/e36c2a4ccd330384fa98b29e52f8601ff62a8f69/research/methods/score_wider_phase.py) · [Historical source hashes](hours.sources.csv) · [Prospective source hashes](forward-hours.sources.csv)

Run these commands from this folder with the repository Python environment. The first four read the original local archives. The last reads the saved cash and probabilities and the official local standings. The checked-in CSVs contain the underlying frozen hours and daily results.

```sh
python grade_books.py 2025-10-03 2026-02-16 hours.csv
python switch.py
python switch.py --verify
python grade_books.py 2026-02-28 2026-03-03 forward-hours.csv --curves /private/tmp/sfh-thermal-gate/buffer180-fixed/router/curves
python report.py
```
