# A 6 MW physical short correction to the native ladder

The native book already forecast a substantial short position in the hours where the original physical model’s negative tail paid. Across 201 delivery dates and 468 hours with a physical spread below −€15/MWh, 405 hours had an expected native sale greater than 6 MW. Their realised spread averaged −€10.62/MWh, with a mean native forecast position of −34.6 MW. In the other 63 hours, where the registered rule allowed an additional short, the realised spread averaged **+€9.53/MWh** and 50.8% were negative. The correction changed dispatch in 15 hours, when the realised spread averaged +€13.02/MWh. It cost €1,185 before stress.

## Conditional cash against native

Each cell is the change in EUR under the specified linear settlement response. Stress charges €5 per changed net MWh. The final column also removes each policy’s two best daily stressed lifts within each period. All dates are simulated UTC deliveries.

| Period | Days | Short lift | Short €5 | Short €5 ex best two | Long lift | Long €5 | Long €5 ex best two |
|---|---:|---:|---:|---:|---:|---:|---:|
| Aug 1–Sep 30 | 61 | +160 | +10 | −912 | +3,841 | +3,134 | +1,339 |
| Oct 1–Nov 30 | 61 | −1,435 | −1,645 | −1,725 | +2,302 | +1,102 | −781 |
| Dec 1–Jan 12 | 43 | −211 | −271 | −367 | +1,009 | −311 | −2,098 |
| Jan 13–Feb 26 | 36 | +301 | +271 | 0 | −2,279 | −3,029 | −5,233 |
| All eligible dates | 201 | −1,185 | −1,635 | −2,556 | +4,873 | +896 | −1,744 |

At €15 per changed net MWh, the short lost €2,535 and the long lost €7,058. Removing the two best unstressed dates leaves −€2,166 short and +€1,988 long. The short changed 90 MWh and the long 795 MWh. Six days gained and five lost from the short. The short reverse placebo finished within €1 of native. Full original V5 earned €419,359 over native before stress and lost €419,858 relative to native after €5 per changed MWh. It changes the whole position. Holding the published settlement fixed gave −€1,175 short and +€4,960 long relative to native.

## Forecast sign and public leaders

On 32 dates with historical native spread components reconstructed to within €0.000051/MWh of the original center, 60.3% of 73 extreme negative V5 calls settled negative versus 50.0% of 102 extreme negative V3 calls. Average realised spreads in those separate groups were −€9.16 and −€13.33/MWh. Only five V5-negative-tail hours explicitly opposed V3’s spread sign. For positive tails, V5 hit 60.3% in 277 hours and V3 hit 74.7% in 99. Among the 59 extreme V5 positive calls opposed by V3, realised spread averaged −€15.97/MWh.

The median public-position fit for three previously fixed peer identities, applied from October, implied an exposure at or below −15 MW in 69 hours. Of these, 62.3% settled negative. Requiring the V5 negative tail leaves 39 hours and a 64.1% hit rate, with native already expecting −32.3 MW on average. Just four hours met that public fit and the new rule’s weak-native condition. One of the four changed a fill and lost €337. The public fit uses aggregate noon-release P&L and includes V5 spread as a feature. It cannot identify private team fills or establish what any peer predicted.

Across 140 complete noon release windows reconciled to our official P&L within €0.20 each, the short earned €361,764, native €363,108, full V5 €539,705, and we actually earned €365,052. Cumulative public third-place increments on exactly these windows were €442,422. Named official totals were €181,834 for aLLMighty aLLMonds, €623,220 for gex, €475,069 for Els Quantre Fantàstics and €867,894 for Gaians. Third-place increments can join different team identities across days.

## Gate rule and replay

- A raw untrailed V5 premium below −€15/MWh and expected native net at or above −6 MW select the short. Expected native net uses the corrected gate V5 DA forecast and all original native orders marketable at that price. Lower the nearest native 6 MW ask by up to €5, respecting at least €5 of predicted physical fair edge and €0.0001 separation from the existing bid. The mirrored positive rule only changes the nearest bid. The short placebo raises the same ask by the same distance.
- Each historical day uses the complete frozen native and V5 ladders, official accepted book, published clearing and settlement, and released 24-hour rival curves after removing the actual orders. The original book must reproduce observed clearing and admit both observed side fills within queue bounds. For a changed book, the estimate places rival orders first at an exact price tie. Published settlement and a linear response of −€0.01843/MWh per additional net MW are both reported. This coefficient is a simulation assumption. Public peers retain actual official cash.
- The historical window contains 201 of 210 dates. The original native source was missing Jan 24. Original V5 receipts were missing Jan 28 and Feb 20–26. Two hundred original native books are predeadline paper captures and one is the before-deadline accepted native payload. Every included V5 receipt carries the original forecast and order hashes and a predeadline server timestamp.
- The untouched registration was timestamped on simulated March 15 for March 19–30. It fixes both sides, the short placebo, untouched native and full V5, timing, costs, date splits and top-two removal. Forward credit requires independently recorded predeadline exact order arrays with the published round identity and clock. Zero-selection rounds count.

[Gate registration](registration.json) · [Historical daily scores](historical/daily.csv) · [Stress and concentration](historical/summary.csv) · [Forecast calibration](historical/calibration.csv) · [Selections and changed fills](historical/selections.csv) · [Source digests and missingness](historical/coverage.csv) · [Public matched windows](historical/peer-windows.csv) · [Hourly replay](historical/hourly.parquet)

Run `books.py` with the paper source cache and read-only platform credentials to seal registered rounds. Run `grade.py` for historical scores or `grade.py --forward` for sealed scores. Run `diagnostics.py OUTPUT_DIRECTORY FIRST_DATE LAST_DATE` to produce the coverage, sign and peer panels. The scorer accepts `SFH_AUCTION_METHODS` pointing to the directory containing the upstream replay engine. [Pinned curve engine](https://github.com/Krzysztof-Ad/SFHackathon/blob/e3bdc2b9aaa926dae0fe32c0db78b07c574ed484/research/methods/score_wider_phase.py)
