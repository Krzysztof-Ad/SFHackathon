# Which auction challenger deserves a live trial?

The live writer restored V3 on simulated March 10. V4 at 1 MW per side made +€966.75, −€465.94 and −€530.62 on its three completed official books, or −€29.81 overall. The first two belonged to a separate trial from the third. The third book crossed its new €250 loss budget when the released mark was −€490.24. The watchdog restored V3 at its normal 20 MW per side. V3 earned €33,438.29 officially across the eight complete days from March 11–18, including a −€25,005.18 day and a +€30,849.76 day. Three days at 1 MW cannot establish which predictor earns more at 20 MW. The first two days have genuine pre-clearing V3 comparisons. [Official trial comparison](simulator-strategy.md#live-v3-exposures-and-the-bounded-v4-trial)

## Testing delayed thermal restarts

A planned unit can remain offline after the end of its first notice. For each delivery hour, estimate the unannounced offline MW using outage durations from 249 matured 2023 announcements. Among those events, 51.4% extended more than 12 hours and 10.0% more than 48 hours. At each gate the feature reads only the latest published version, ignores already-announced offline periods, and aggregates four quarter-hour estimates. The estimate describes notice revisions. Actual restart times by unit are unavailable. [Feature definition](../methods/replay_planned_outages.py)

We added expected offline MW to V4's three spread estimators and left its clearing forecast and order construction intact. We fitted each 2024 half at its opening gate. For the 2025 replay we froze both fits at the January opening gate, joined the same released auction and settlement prices to both books, and allowed historical physical features to update through each gate. All rows below use 1 MW per hour per side. The €5 and €15 columns move the price against each order, recheck whether it would fill, and hold settlement fixed. Amounts are rounded EUR.

| Period | Policy | Gross | €5 adverse | €15 adverse |
|---|---|---:|---:|---:|
| 2024 H1 | V4 | 39,696 | 21,515 | −5,119 |
| 2024 H1 | V4 with outages | 37,111 | 20,020 | −5,727 |
| 2024 H2 | V4 | 44,455 | 25,851 | −569 |
| 2024 H2 | V4 with outages | 46,545 | 27,427 | 2,715 |
| 2025 Jan 1–Mar 11 | V4 | 22,211 | 14,328 | 5,027 |
| 2025 Jan 1–Mar 11 | V4 with outages | 24,897 | 16,298 | 5,130 |
| 2025 Feb 20–Mar 11 | V4 | 3,267 | 291 | −1,793 |
| 2025 Feb 20–Mar 11 | V4 with outages | 3,640 | 955 | −1,909 |

Over 70 simulated days the feature gained €2,686 gross, but its worst day fell to −€1,892 from −€1,623. It lost €495 gross across both 2024 halves. Later live windows reuse gate outlooks and reconstructed input vintages from our ledger. The official writer refits more frequently, and its own volume can change prices. [Outage replay](../methods/replay_v4_extensions.py) · [Gate rules](../../task/data-and-timing.md)

## Change quotes only when a restart is at risk

The leading challenger uses the original V4 book unless an hour has positive expected unannounced offline MW. A missing estimate uses the original spread. This limits changes to the products for which the new input has a physical interpretation. We tested this rule after inspecting the always-on outage results. The same 2024 and 2025 samples therefore count as development evidence. [Callable order policy](../../src/strategy_outages.py)

| Period | Selective gross | Selective €5 adverse | Selective €15 adverse |
|---|---:|---:|---:|
| 2024 H1 | 37,438 | 19,764 | −5,460 |
| 2024 H2 | 45,640 | 26,258 | 2,035 |
| 2025 Jan 1–Mar 11 | **25,102** | **16,443** | **6,135** |
| 2025 Feb 20–Mar 11 | 3,758 | 978 | −1,634 |

Against V4, this rule gained €2,891 gross and €2,115 under €5 stress over the 70 simulated days. Both had the same worst gross day (−€1,623). On the full 2024 archive the selective variant earned €83,078 versus V4's €84,151. Its worst 2024 day lost €2,135 versus €1,865 for V4. Across ten consecutive seven-day blocks beginning January 1, the selective variant beat V4 on seven at gross and on seven at €5 adverse. Its gross advantage was €1,196 after removing its best week. The feature is a candidate for forward paper comparison at 1 MW.

For simulated March 17 we froze the two books while the organizer still showed the round open at 20:44:29 UTC, 30.6 seconds before its deadline. No product had a positive extension estimate. V4 and the selective policy therefore both earned €1,455.31 in paper fills. This verifies fallback behavior on an unaffected day. The exact pre-auction JSON has SHA-256 `d2a44c8f1497d55d813008667da3c8b354015e1b222f002bfe01506c9e632e84`.

March 18 and 19 also had no qualifying exposure. On **March 20**, a pre-clearing capture at 20:47:46.988 UTC, 13.01 seconds before the deadline, identified ten affected delivery hours at 14:00–23:00 UTC, peaking at 613 MW. The selective strategy earned **€394.55 versus €420.95 for V4**. At €5 adverse it earned €248.67 versus €270.07. At €15 adverse it earned €63.88 versus €54.93. Its first affected forward day cost €26.40 gross. These forward results support keeping the strategy in paper trading. The exact capture has SHA-256 `c145b7320933bf3e4d66cd639733b0d74a5b20ea4010586df8c45d7e7ff53ce8`. [Capture future books](../methods/paper_v4_outage.py) · [Score a capture](../methods/score_paper_outage.py)

March 22 had positive extension estimates in all 24 hours, peaking at 341 MW. The reusable capture tool saved its book 11.55 seconds before the deadline. The challenger changed 41 of 48 limits, but gross cash tied V4 at €1,335.22 on 22 MWh. At €5 adverse it earned €1,264.05 versus €1,167.86. At €15 adverse it earned €859.70 versus €835.35. Across the three frozen and fully settled books (March 17, 20 and 22), its gross difference was **−€26.40** and its €5 adverse difference was **+€74.79**. The March 22 capture has SHA-256 `72a1121717804b0a7d2a2fd3e3a39cc2d96478a45d2a7563a77fb0ea488437be`.

## Alternatives on identical auction prices

- **Average V3 and V4 limits.** At 1 MW on 8,772 released 2024 hours, V4 earned €84,151 gross and €47,366 under €5 adverse entry. Equal-weight limits earned €75,808 and €39,326. Skipping hours where the models would take opposite sides at their mean predicted clearing price earned €72,763 and €38,522. The blend did win on February 13–28, but over January 1–March 10 replays it earned €15,397 gross versus V4's €17,418. This study reproduces model refits during 2025, so its totals differ from the frozen-fit outage study. [Blend replay](../methods/replay_model_combination.py)
- **Joint clearing and spread scenarios.** Among 60 prior same-hour days with similar gate residual demand and thermal margin, select buy and sell limits that maximize average cash across the paired outcomes. Recenter the historical forecast errors on V4's current prediction and price in a €5 entry shock. This was the strongest scenario variant, earning €74,518 gross, €38,175 at €5 adverse and −€6,637 at €15 adverse on the 2024 archive. V4 earned €84,151, €47,366 and −€5,688 on those hours. [Scenario replay](../../src/strategy_scenarios.py)
- **Directional spread persistence.** With a €5/MWh signal threshold, the last 24 released spreads plus the previous seven eligible same-hour observations earned €19,879 gross through March 10. The separate V3-based conditional-limit research reference earned €21,378. Persistence held up better under €15 adverse entry (€4,219 versus €3,386) but gave up over half the reference's 2024 gross. The conditional reference is a development variant of V3. [Pinned replay and model](https://github.com/Krzysztof-Ad/SFHackathon/tree/69cf429ab43f46a4f91138feab54912387478d7d)

The blend also had three complete days of genuinely prospective paper books. Across March 12–14 V3 earned €1,456.77 gross / €967.93 stressed, V4 earned €1,235.15 / €1,048.97, and the blend earned €1,221.26 / €1,177.08. Books were fixed before clearing. The cash differences use strict fills at the observed market prices.

## Live check through March 27

At 20:56:19 UTC on November 28 the official provisional team score was **€163,456.65, rank 11**. V3's 17 complete official books from simulated March 11–27 earned €87,557.48 at the 20 MW per-product side cap. Eleven days were profitable. Sells contributed €113,026.62 and buys −€25,469.15. March 26 lost €28,715.70 and March 27 recovered €13,614.77.

We froze another paper book for March 27 at 20:54:20 UTC, 39 seconds before clearing. All 24 hours had positive expected outage MW. At 1 MW per side V3's submitted limits would have filled 21 sells and one buy for +€680.74. Plain V4 would have filled 18 buys for −€625.67. The outage model would have filled 20 buys for −€771.85. The captured file has SHA-256 `a163ab220c80dbc8dd07a96fc3db327903e319dc1d0e48dd64e459f053fd2e6c`.

| Four pre-clearing books, March 17, 20, 22 and 27 | Gross EUR | EUR at €5 adverse entry |
|---|---:|---:|
| V3 submitted limits repriced at 1 MW | 2,246.44 | 1,947.10 |
| V4 paper | 2,585.81 | 2,197.20 |
| Selective outage paper | 2,413.23 | 2,035.02 |

These four comparisons use strict fills and hold the observed market prices fixed, including any impact of the official V3 orders. All four have complete 24-hour settlement. The outage feature trailed plain V4 by €172.58 gross and €162.18 under stress. The live writer continued running V3.

## Reproduce the comparisons

Run from the checkout with the organizer archive extracted. The V4 replay takes its model from the pinned trial release. Supply the local ledger and exclusive live end date to add the simulated 2025 period. This option makes read-only requests for published outage notices.

```sh
git fetch origin trial/live-model-comparison
git show ebce618:src/strategy.py > /tmp/sfh-v4-ebce618.py
uv run --locked python research/methods/replay_v4_extensions.py "$ARCHIVE_DIR" \
  --v4-source /tmp/sfh-v4-ebce618.py --ledger "$LEDGER_PATH" --live-end 2025-03-12
uv run --locked python -m sfhackathon.strategy_scenarios "$ARCHIVE_DIR" \
  --v4-source /tmp/sfh-v4-ebce618.py
uv run --locked python research/methods/replay_model_combination.py 2024-01-01 2024-12-31
```

For a pre-clearing paper comparison, point `V4_RELEASE` to the pinned V4 checkout containing both `src/strategy.py` and `src/live.py`. The command verifies the same open round before and after planning. After all 24 settlement prices release, pass its saved round JSON to the scorer.

```sh
uv run --locked python research/methods/paper_v4_outage.py --archive "$ARCHIVE_DIR" \
  --v4-release "$V4_RELEASE" --ledger "$LEDGER_PATH" --output-dir "$PAPER_DIR"
uv run --locked python research/methods/score_paper_outage.py "$PAPER_DIR/$ROUND_ID.json"
```
