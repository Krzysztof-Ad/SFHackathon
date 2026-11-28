# Midnight cutover to 60 MW

Midnight in Prague on November 29, 2026 is 23:00 UTC on November 28. Each round takes its limits at its start. At the scheduled cutover, a round lasts 30 seconds, has 24 one-hour products, and allows 60 MW of buys and 60 MW of sells per product, with up to ten rows per side. A single accepted replacement covers the whole day. [Competition schedule](../../task/README.md#competition-clock-and-caps)

## What runs automatically

The launchd service `dev.sfhackathon.live` runs the isolated V3 release `f0b3bba`. On every open round it fetches the brief and current book, calculates its plan, persists the full request, and sends it once. It reads both volume caps and the row limit from that brief. For a normally in-bounds hour it builds ten 6 MW bids and ten 6 MW offers. Their distance from the predicted settlement ranges from €4.50 to €35/MWh, increasing with rung number. The pinned writer uses fixed rung spacing across hours. An out-of-bounds or nonfinite proposal can yield fewer rows. The active writer picks up the new limits without a configuration change or restart. [Pinned order builder](https://github.com/Krzysztof-Ad/SFHackathon/blob/f0b3bba/src/strategy.py#L508-L571) · [Live submission](https://github.com/Krzysztof-Ad/SFHackathon/blob/f0b3bba/src/live.py#L504-L593)

On a scratch ledger using the installed V3 interpreter, the July 15 gate outlook and revisions produced 480 validated orders. Each side totaled 60 MW in each of 24 hours. The 47,509-byte request took 44–51 ms across eight warm preparations. Three simultaneous live input reads took 0.26 s. Cold initialization and preparation took 6.17 s before the live reads. This rehearsal changed the caps to match the scheduled phase and recorded the request in the scratch database only. In the 50 live 60-second rounds sampled before 22:46 UTC the minimum time left at acceptance was 48.4 s and the median was 54.4 s. Transport and brief preparation can vary on the new clock.

The official-book checker reads a single round. It verifies that official orders and receipt match the local writer's saved UUID, revision and payload, and reports product count, MW per side, MW per rung and seconds before the deadline. Run `uv run --locked python research/methods/check_phase_book.py` after the round opens and the writer logs acceptance. For each of the first three rounds compare its output with the actual brief. A 409 at the round boundary means the brief can still be in preparation. Use the same writer and its saved pending request for recovery. [Read-only checker](../methods/check_phase_book.py) · [Order recovery](../../task/order-operations.md#retry-and-reconcile)

## How other teams can move us

A bigger cap permits bigger net flows. Rival bids on opposite sides may offset. To isolate a coordinated move, we removed our actual 20 MW-phase book, verified it reproduced the official fills, and added an identical net rival order in **each hour** of each date. Six rivals using their additional 40 MW on the same side produce a 240 MW shock. Fifteen produce 600 MW. Their hypothetical orders are fully marketable. All original competitor orders stay in the curve. Reinsert our native 60 MW V3 ladder and recompute its auction price and fills. For a settlement sensitivity, reduce released settlement by €0.0187/MWh for each added net MW bought by the hypothetical rivals and by us relative to our original filled net position. The settlement coefficient is estimated. Rival direction and participation are scenarios. [Stress replay](../methods/phase_crowding.py) · [Empirical impact estimate](curves-balancing-and-thermal-notices.md)

| Rival net MW added every hour | July 1–12 native V3, fixed settlement | July 1–12 with estimated feedback | 90th-percentile July absolute clearing move | Full June with estimated feedback |
|---|---:|---:|---:|---:|
| −600 (sell) | €69,708 | €28,109 | €9.05/MWh | −€10,467 |
| −240 (sell) | €75,833 | €52,467 | €3.84/MWh | €75,613 |
| 0 | €85,699 | €83,655 | €0 | €170,503 |
| +240 (buy) | €103,540 | €130,112 | €4.03/MWh | €313,623 |
| +600 (buy) | €127,681 | €209,573 | €9.66/MWh | €589,383 |

In these July auctions V3's neutral replay filled 6,183 MWh of sells and 568 MWh of buys. Persistent rival selling depressed clearing and reduced the spread our sales earned in the feedback scenario. Tightening V3's outer-rung span from €30.50 to €14 increased July neutral stressed cash from €83,655 to €111,653, but worsened the worst day from −€26,946 to −€41,641. With 600 MW of additional rival selling, the tighter book underperformed native V3 in both June and July. Open the phase on native V3. Compare alternative prices and sizes on the actual 60 MW curves and released settlements before promoting them. Public aggregate curves do not identify individual rival trades. [Directional and equal-size ladders](https://github.com/Krzysztof-Ad/SFHackathon/blob/9ba2623/research/application/directional-size-ladders.md)
