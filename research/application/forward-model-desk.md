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

- **Thermal clearing and trailing spread.** A reconstruction of Karol’s gas/coal/carbon clearing correction and V4 spread mix earned €20,991 across 696 competition hours, versus €17,991 for V3 at 20 MW on April 12–May 10. It won 10 of 29 paired days. Removing the 25% trailing spread improved the reconstruction to €35,779. The result concerns the single-row phase and does not establish an ordering at 60 or 180 MW. [Team proposals](../../docs/ideas/index.md)
- **Predicting the physical errors.** Model load, wind, solar and available thermal errors independently from gate features. Learn the historical relationship of these four outcomes with settlement spread, then blend the predicted spread equally with the V3 spread model. With the same corrected clearing model, the reconstruction earned €66,044 over those 696 hours. Earlier and later slices both beat V3. The historical balancing equation’s training R² of 0.933 uses realised physical errors. The tradable version must forecast them. This version first froze paper quotes on May 16. [Team proposals](../../docs/ideas/index.md)
- **Looking for competitor positions.** Count increments of exactly 20 MW in each released aggregate curve and subtract sell increments strictly below clearing from buy increments strictly above it. On the sampled zero-team January and June 2024 curves the proxy averaged 0.01 qualifying buys and fewer than 0.01 sells per hour. Competition hours averaged 3.15 eligible buys and 4.77 sells. It misses aggregated price ties and smaller orders. Even the same-hour, after-clearing correlation with realised spread fell from +0.16 in Feb 1–Mar 10 to approximately zero in Apr 12–May 12. A gate-available two-day-lagged, 48-hour mean had correlations of −0.19, −0.01 and +0.03 in the three chronological blocks. These results give little reason to trade from this proxy.

## May competition auctions

The full 12-day result for the day-wide settlement model was €2,911 against €39,174 for V3 over May 12–23. It won two days, tied one and lost nine. The largest relative loss was €10,327 on May 21. Close this candidate at 20 MW.

The physical forecast was more promising. We saved both limits before each deadline for May 16–28, then re-cleared 312 hourly auctions with each model in turn. At 20 MW the physical strategy earned €84,310 against €63,394 for V3. The median daily gain was €469. Removing the best day left €3,980 of the €20,916 advantage. Its worst day was −€24,298 against −€22,563 for V3. Charging €15 per filled MWh left €10,810 for physical and −€18,257 for V3. This is an adverse settlement sensitivity with fills fixed. [Frozen model and curve scorer](https://github.com/Krzysztof-Ad/SFHackathon/tree/c1a03612e9c2443197d1fb565f2ea00acf7dae9d/research/methods/thermal_gate)

### Does agreement between the two spread forecasts identify good hours?

We also routed each hour to the physical book only when the direct V3 spread head and the four-component physical head predicted the same sign. On April 12–May 10 this earned €17,576, versus €17,991 for V3 and €66,044 for always using physical. On May 16–28 it earned €80,968, behind physical’s €84,310, but reduced its worst daily loss to €21,745. Agreement explains little of the earlier gain. This routing rule was conceived after seeing both periods. [Comparison script](../methods/physical_consensus.py)

### Live trial with V3 as control

Six delivery hours are selected by `UTC hour % 4 == delivery date ordinal % 4`, rotating through the day without consulting forecasts. The other 18 hours retain the ordinary 20 MW V3 book. The writer stores two V3 counterfactuals before sending, one at the same size and one at the ordinary cap. The watchdog restores commit `f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff` after each accepted book. The scorer removes the team's actual orders from each released curve, inserts each counterfactual separately and holds settlement fixed. It first checks that reinserting the actual book recovers the published clearing prices and fills.

| Simulated day | Trial size in six hours | Official team P&L | Equal-size V3 | Full-size V3 | Effect of changing the limits at equal size |
|---|---:|---:|---:|---:|---:|
| May 28 | 1 MW | €17,660.61 | €17,529.74 | €15,590.16 | +€130.87 |
| June 1 | 1 MW | €2,516.86 | €2,358.41 | €1,149.78 | +€158.45 |
| June 4 | 5 MW | −€10,752.22 | −€11,005.42 | −€11,725.22 | +€253.20 |
| **Three live rounds** | | **€9,425.25** | **€8,882.73** | **€5,014.72** | **+€542.52** |

Amounts in the last column subtract the displayed, rounded book totals. The hourly replay reproduced each official team total within €0.01. The June 4 six-hour allocation earned €13.28 versus −€239.93 at the same 5 MW. The other 18 V3 hours accounted for the day's loss. Two of the three trials happened to use the same six-hour group. The trial ended after the third comparison with the ordinary V3 writer active. The full 20 MW physical paper book's edge over May 16–June 3 fell to €5,110 across 19 days. Removing its strongest day left −€11,825. The rotating six hours still gained €12,942 at 20 MW, including €5,014 after removing their strongest day. Keep testing the rotation and the blended limits on paper. [Second trial release](https://github.com/Krzysztof-Ad/SFHackathon/tree/de880a9d7206b314e9fe1d9a83786e69c8a859cf) · [Independent trial grader](https://github.com/Krzysztof-Ad/SFHackathon/blob/5644d00df68a5251b5b3e04753011fab2ad4eb46/research/methods/thermal_gate/grade_mixed.py)

On May 28 the new limits avoided losing fills at 11:00 and 15:00 UTC. The other four experimental hours earned the same as matched V3. Reducing exposure accounted for €1,939.58 of the full-size comparison. Across 13 predeadline paper days, the six-hour cohort's equal-size gain was €569 at 1 MW, €2,638 at 5 MW and €9,121 at 20 MW. Excluding the strongest day left €310, €1,345 and €3,941 respectively. These paper totals include May 28. [Guarded trial release](https://github.com/Krzysztof-Ad/SFHackathon/tree/10596b07d8947827b266b962c8bea8f43f4048e9)

### Forecast vintages, neural networks and fuel timing

- Holding the thermal predictor and price response fixed, using twelve gate-eligible provider vintages reduced April 12–May 6 load error from 656 to 630 MW and wind error from 1,415 to 1,369 MW. On the same days, strict price-taking profit fell from €52,343 to €15,608. On May 7–10 it fell from €14,175 to €13,178. Better average MW error alone gives insufficient evidence to change the price limits.
- On a common input panel of provider forecast vintages, adjacent delivery-hour forecasts and past morning errors, a two-layer neural network (48 and 16 units, 50 epochs) earned −€23,924 on April 12–May 6 and −€19,236 on May 7–10. The regularized linear version earned €41,281 and €11,930. These 20 MW price-taking replays support the simpler fit on these windows.
- Reprice the pinned DA model with each gate's latest eligible gas, coal and CO₂ quotes and apply the resulting limit change to the submitted V3 book. On April 12–25 the clearing-price MAE improved from €5.07 to €4.52/MWh while strict 20 MW price-taking P&L fell from −€7,394 to −€12,121. On April 26–May 6 the figures were €20,742 and €20,618. On May 7–15 they were €25,039 and €25,935. This isolates the effect of the daily fuel vintage. The full thermal model also changes the functional form and spread prediction.

The follow-up [V3–thermal switching study](v3-thermal-switch.md) explains the April 24 and May 23 trades, compares fixed, blended and regime-switched books, and records a prospective reversal on June 13.
