# Switching between full V5 and native V3

The aggressive book uses the original untrailed V5 physical forecast and its tapered volumes. The fallback is native V3 at the same cap. A decision at noon UTC on D−1 selects the book for all 24 hours of delivery day D. The next round is the first opportunity to react to new evidence. V3 can lose money on a falling market.

## Simple switch registered before February 25

For the February 25–March 8 delivery days, count how many of the other 20 teams gained EUR over the last two consecutive published noon standings, ending at the current gate (D−1 noon). Use V5 for all 24 hours if at least 14 gained, otherwise V3. A zero change counts as neither a gain nor a loss. Require the same team set, game and history revision, and both snapshots to precede the submission deadline. If the current table is unavailable in time, choose V3 and report the missing observation. This read-only benchmark fixes the threshold independently of historical selection profit.

This ticker measures how many rival trading books made money. A rising electricity price or a large positive spread is a different observation. The useful forecasting target is whether the additional V5 fills beat V3 on tomorrow's auction. Report cash for all three policies, the effect of EUR 5 per changed net MWh, and how results vary across months.

## Historical tests

On 136 matched 60 MW delivery days (October 1–February 16), the 14-of-20 switch chose full V5 on 41. It earned EUR 572,414, always V3 earned EUR 329,870 and always V5 earned EUR 613,362. The switch gained EUR 242,544 versus V3 before stress and EUR 68,872 after EUR 5 per changed net MWh. It lagged V5 by EUR 40,948. October alone lost EUR 84,170 versus V3, while January gained EUR 107,541. Twenty-three days lacked an admissible breadth observation and defaulted to V3. For 134 overlapping dates the independent curve grader reproduced the two parents' daily cash to within EUR 0.07. [Daily cash](../methods/full-v5-breadth/historical.csv) · [Gate rule](../methods/full_v5_breadth.py)

Among the 34 held-out instances of a broad rally, it lasted through the next one, two and three scoreboard updates on 15, 8 and 3 occasions. After a broad loss the corresponding fractions were 10/24, 5/24 and 2/23. These are empirical run lengths; they do not estimate the chance that V5 beats V3. The model using the last phase predicted the two updates overlapping delivery less accurately than the historical class frequencies on the Brier score. [Duration and probability study](https://github.com/Krzysztof-Ad/SFHackathon/blob/84b87ce/research/application/field-phase-duration.md)

The independently registered probability model added physical forecast information to recent rival breadth. Across 103 out-of-sample delivery days it earned EUR 461,833, versus EUR 351,173 for native V3 and EUR 550,169 for full V5. Its Brier score was 0.2545 versus 0.2485 for a constant probability. Lower is better. Across three fresh March 1–3 delivery days it selected V3 each time and earned EUR 93,209. Full V5 earned EUR 192,903, despite losing to V3 on the third day. The February 28 gate lacked an admissible selector capture. [Registered model, gate receipts and cash](https://github.com/Krzysztof-Ad/SFHackathon/blob/be2761720b9e5afc3dc9f47433dff3cab2f52dae/research/methods/full-v5-field/README.md)

## Prospective breadth switch

Nine of twelve registered dates had both predeadline selection receipts and settled books. February 25–27 lacked a qualifying selection receipt. Across February 28–March 8 the 14-of-20 rule chose V5 six times. It earned EUR 133,552, versus EUR 95,866 for V3 and EUR 203,440 for full V5. After EUR 5 per changed net MWh, its advantage over V3 was EUR 13,890. Removing its two best incremental days turned its gross advantage over V3 into a EUR 43,823 loss. Full V5 also won the nine-day total, so this sample does not support promotion of the switch. [Paired daily results](../methods/full-v5-breadth/forward.csv)

## Where the physical book gains

Selecting V5 only when native would fill no MW at V5's gate-time forecast clearing price exposed sharp swings. Across 135 historical days, replacing 606 such hourly books gained EUR 40,285 at the published marks, and EUR 7,505 with estimated settlement feedback. The two best days accounted for more than the entire modeled gain. A separate one-rung test when both models agreed selected 458 hours; full V5 beat native by only EUR 2,134 inside those hours, out of EUR 261,024 across all hours. [No-fill experiment](../methods/native-flat/protocol.md) · [Agreement test](https://github.com/Krzysztof-Ad/SFHackathon/blob/1232c1b244965639c17b7b73ffa13de218940808/research/methods/underfilled-agreement/README.md)

A quarter-based switch picked V3 for Q1. On 23 subsequently scored February 17–March 19 days, full V5 earned EUR 250,597 after modeled feedback against V3's EUR 68,764. Strong January performance for native did not generalize to March. [Seasonal replay and later check](https://github.com/Krzysztof-Ad/SFHackathon/blob/78ff176ac237e6cf9d97f9ef96918f57b41b1eb5/research/methods/seasonal-v5/method.md)
