# Two 6 MW V5 rungs in each native V3 side

The mixed book substituted the original untrailed V5 bid and offer prices at zero-based ranks 2 and 7. Rank zero is the most competitive on each side. Each side still contained ten 6 MW orders. If the resulting best buy met or exceeded the lowest sell, the entire hour reverted to native V3. The full original V5 comparator used all its signed prices and tapered volumes. Every hour used the accepted native book or its original pre-submission shadow. Where the auxiliary native receipt was missing on November 28, the scorer recovered the confirmed native book from the ledger. Each alternative was separately re-cleared after removing the official accepted orders and verifying that reinserting them recovered official buy and sell fills and the clearing price. [Replayer and observer](mixed_two.py)

## Public releases

All 74 official noon windows from September 30 noon to December 13 noon reconciled. The figures below group returns by the month of each closing noon. The €5 stress charges €5/MWh for the absolute change in hourly net fills relative to V3. It is a sensitivity to adverse settlement movement, applied after re-clearing each book. [Returns by release](mixed_two_releases.csv)

| Cut month | Releases | Native V3 | Mixed | Full V5 | Mixed over V3 | After €5 stress | gex | aLLMighty aLLMonds | Els Quantre Fantàstics |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| October | 31 | −€37,005 | −€35,859 | €17,009 | +€1,146 | −€4,125 | €197,667 | €39,814 | −€13,439 |
| November | 30 | €147,711 | €157,419 | €212,094 | +€9,708 | +€4,757 | €221,637 | €144,317 | €146,723 |
| December 1–13 | 13 | €34,762 | €36,109 | €284,680 | +€1,347 | +€376 | €133,808 | €88,012 | €219,807 |
| All | 74 | €145,468 | €157,669 | €513,783 | +€12,201 | +€1,008 | €553,113 | €272,143 | €353,091 |

The mixed rule beat native on 41 releases, with +€9,132 after removing its best gain and a worst relative window of −€2,944. Mixed's worst release earned −€26,130. On cumulative noon results its maximum drawdown was €92,930 versus €87,563 for native V3 and €157,008 for full V5. The team actually made €148,377 on these windows and had an €84,083 drawdown. Holding official settlements fixed, the mixed rule changed 2,239 MWh relative to native. It captured just 3.3% of the full V5 gain. The crossing check sent 1,061 of 1,776 hours back to native. Those hours contained €330,513 of the full model's €368,315 uplift over V3. The other 715 hours contained €37,802 for pure V5 and €12,201 for the mixed book.

## Independent prospective cohort

The unchanged rule was registered at 00:11:42.733 UTC for December 22–January 2 inclusive. A full pair requires a saved mixed-book grid and a server response confirming the same round remained open after the grid was written. The observer hashes original V5 and native sources, verifies the official caps, and saves the receipt before the deadline. Missing, void, ended or changed-cap rounds remain gaps. The same three rival teams and the €5 absolute changed-net-MWh stress were fixed before the first round opened. Use `mixed_two.py grade 2025-12-22 2026-01-02 fresh` to score the captured books. [Frozen registration](mixed_two_registration.json)

All twelve December 22–January 2 books were sealed before their individual deadlines. On 288 hourly products, 178 reverted to native. Native earned −€3,841, mixed −€790 and full V5 +€162,594. Mixed beat native on six days. Its €3,052 gross improvement falls to €1,150 after €5 per changed net MWh and to €566 after removing its best day.

The eleven complete noon intervals covered December 22 noon to January 2 noon. Mixed earned −€14,563, native −€16,845 and full V5 +€129,170. Gex earned €162,507, aLLMighty aLLMonds €83,118 and Els Quantre Fantàstics €163,571. Mixed's €2,282 advantage over V3 falls to €470 after the €5 stress and to €79 when the best interval is excluded. The dedicated paper confirms a small gross benefit and little difference to our gap to the leaders. [Matched prospective releases](mixed_two_forward_releases.csv)

## First supervised attempt and startup evidence

The official simulation trial `2ad6f1d4-fbf3-452e-9799-e798c8566357` began at 00:28:17 UTC on November 29, 2026. At 00:28:53 the health watchdog stopped it, and at 00:28:54 it restored the pinned V3 incumbent. Its ledger contains zero reserved rounds, zero accepted rounds and zero candidate audit JSON files. No orders or cash are attributable to this trial.

The timing check used four isolated fresh Python processes, the candidate release's own Python environment, a copy-on-write clone of the verified historical cache and read-only SQLite connections. Under concurrent load complete credential, team, archive and normal V3-fit startup took 13.896, 12.212, 12.051 and 11.463 seconds with one numerical thread. The change applies to the candidate process before numerical imports and leaves the 45-second health deadline intact. Independent refits of the exact same 27,000 input rows (Parquet SHA-256 `86ad9e317e40d1a00aecd815c924e3e2df43bbbfaf837cdd56e8db8d8fa501e4`) gave identical tree-node arrays for both V3 components at one and eight OpenMP threads. All 1,080 clearing, spread and center predictions on 45 days were exactly equal. All 21,600 native limits matched. The new trial release includes the January 28 fit, whose first eligible registered book was January 29. [Candidate release](https://github.com/Krzysztof-Ad/SFHackathon/commit/94430e4f67718cbd80416f71c57a06005b2fbd4e)

## February 6 official single-book trial

The next supervised trial `b28696e8-0208-4c31-9e97-387ed61ab727` accepted one 480-order book for February 6, 2026 at 00:35:16.991 UTC wall time. Independent reconstruction from the original V5 forecast and pre-submission native orders matched every transmitted row and its 6 MW volume. Seven hours changed four prices each and 17 hours reverted to native after their candidate prices crossed. The watchdog restored V3 at 00:35:17 UTC upon reaching the one-book budget. The next day’s native book was accepted at 00:35:41.470 UTC.

The official accepted book earned **€6,245.11**, buying 102 MWh and selling 264 MWh. Removing it from the published curves and reinserting it reproduced its cash within €0.005. Inserting the frozen full V3 book into those same curves returned **€6,455.43**, with 96 MWh bought and 270 MWh sold. The mixed policy lost €210.32 relative to V3, or €330.32 after a €5 adverse charge on 24 changed net MWh. Four hours account for the full difference. At 17 UTC an additional 6 MWh buy cost €5.73. At 18 UTC another 6 MWh sale earned €159.61, including the uniform clearing-price change from €120.00 to €119.80. At 19 and 23 UTC the book sold 6 MWh less than V3 each time, giving up €269.41 and €94.79. The single official trial did not replicate the historical average gain. [24-hour reconciliation](mixed_two_official_feb06.csv) · [Accepted-book verifier](mixed_two_official.py)
