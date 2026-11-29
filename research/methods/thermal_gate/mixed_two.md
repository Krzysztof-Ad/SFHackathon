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
