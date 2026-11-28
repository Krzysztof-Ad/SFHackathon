# Which changes earn more than V3 on new auctions?

The live baseline and rollback target is `f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff`. Compare proposals with the original V3 limits for identical delivery hours, volumes and released settlement. For a prospective comparison, freeze each book before the real deadline, remove the incumbent from the released curve, and reinsert each book separately. Hold the competing orders and settlement fixed. This captures entry-price impact and partial fills. Settlement under a changed net position is unobservable. [Task](../../task/README.md) · [Earlier bounded live trial](auction-challengers.md#three-live-calibration-books-against-pinned-v3)

## Day-wide settlement forecast

Summarize 24 gate hours in six four-hour blocks. From each block take technology forecasts, provider disagreements, forecast revisions, thermal capacity and fuel quotes. Add settlement and spread from the preceding 24 finished hours. Fit all 24 settlement targets jointly with regularized linear regression on up to 540 days ending at D−2. Move both V3 limits halfway from their midpoint toward the predicted settlement. Fit weekly for the historical replay and at the gate for forward books. [Predictor](../../src/day_profile.py)

| 1 MW, strict price-taking fills | V3 | Halfway-adjusted V3 |
|---|---:|---:|
| 2024 Jan–Jun | €33,418 | €38,229 |
| 2024 Jul–Dec 30 | €18,200 | €43,565 |
| 2025 Mar 11–31 | €8,332 | €3,770 |
| 2025 Apr 1–15 | €9,103 | €9,192 |
| 2025 Apr 16–May 7 | −€860 | €1,896 |

The 2024 books reconstruct the two pinned V3 half-year fits. The competition comparison uses the 20 MW V3 books actually submitted, normalized to 1 MW, and excludes days with a competing trial. Only complete days enter the totals. The latest retrospective improvement did not persist on the first four predeadline competition books. On May 12–15 the 20 MW curve replay fell behind V3 by €1,924, €121, €8,279 and €3,399. On May 16 the two books earned the same amount. Keep this forecast in paper testing.

## Clearing, physical imbalance and crowding

- **Thermal clearing and trailing spread.** A reconstruction of Karol’s gas/coal/carbon clearing correction and V4 spread mix earned €20,991 across 696 competition hours, versus €17,991 for V3 at 20 MW on April 12–May 10. It won 10 of 29 paired days. Removing the 25% trailing spread improved the reconstruction to €35,779. The result concerns the single-row phase and does not establish an ordering at 60 or 180 MW. [Team proposals](../../ideas.md)
- **Predicting the physical errors.** Model load, wind, solar and available thermal errors independently from gate features. Learn the historical relationship of these four outcomes with settlement spread, then blend the predicted spread equally with the V3 spread model. With the same corrected clearing model, the reconstruction earned €66,044 over those 696 hours. Earlier and later slices both beat V3. The historical balancing equation’s training R² of 0.933 uses realised physical errors. The tradable version must forecast them. This version first froze paper quotes on May 16. [Team proposals](../../ideas.md)
- **Looking for competitor positions.** Count increments of exactly 20 MW in each released aggregate curve and subtract sell increments strictly below clearing from buy increments strictly above it. On the sampled zero-team January and June 2024 curves the proxy averaged 0.01 qualifying buys and fewer than 0.01 sells per hour. Competition hours averaged 3.15 eligible buys and 4.77 sells. It misses aggregated price ties and smaller orders. Even the same-hour, after-clearing correlation with realised spread fell from +0.16 in Feb 1–Mar 10 to approximately zero in Apr 12–May 12. A gate-available two-day-lagged, 48-hour mean had correlations of −0.19, −0.01 and +0.03 in the three chronological blocks. These results give little reason to trade from this proxy.
