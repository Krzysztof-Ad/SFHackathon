# First strategy for the organizer's market

Start with a **1 MW buy limit €5 below predicted hourly settlement and a 1 MW sell limit €5 above it**. In a uniform-price auction those limits let the clearing price choose the side. Both orders can rest together. At most one can fill for the hour. Use the spread model as a paper challenger. The €5 buffer and pilot size are implementation choices. [Auction rules](../../task/README.md) · [[auction-bidding-and-evaluation]]

## Which rules survived a change of period?

The verified organizer archive for the opening game contains 17,544 hourly rows, with 17,532 released settlement labels. Fit each model on all hourly outcomes released by the noon UTC gate for the first day of each evaluation half. Freeze the model for the half. The two rolling controls look back only to the same hour on earlier weeks. Forecast inputs are UTC hour, weekend, the means and provider deviations for load, wind and solar, forecast residual load and announced thermal availability. Each order is 1 MW for one hour. Model marketable limits use the opening brief's bounds of −€500 and €1,200/MWh. The replay fills strictly inside the limit at the historical uniform price, ignores ties, and settles against the actual simulated hourly outcome. Twelve unreleased hours on December 31 are excluded. [Replay and live preview](../../src/strategy.py) · [Official data definitions](../../task/data-and-timing.md)

| Policy | Jan–Jun 2024 P&L | Jul–Dec 2024 P&L | Jul–Dec filled MWh | Jul–Dec worst day |
|---|---:|---:|---:|---:|
| Empty | €0 | €0 | 0 | €0 |
| Always buy | −€26,125 | €14,786 | 4,404 | −€1,993 |
| Always sell | €26,125 | −€14,786 | 4,404 | −€3,086 |
| Training mean spread by UTC hour | €14,332 | €6,477 | 4,404 | −€1,411 |
| Same hour last week | €24,536 | −€1,803 | 4,403 | −€1,759 |
| Mean of four same-weekday hours | €14,733 | −€4,207 | 4,404 | −€1,513 |
| Boosted spread forecast, trade on signals beyond ±€5/MWh | €14,232 | €25,080 | 3,113 | −€1,667 |
| **Boosted settlement forecast, two limits ±€5/MWh** | **€13,471** | **€38,199** | **3,790** | **−€1,852** |
| Choose limits from 160 similar historical hours | −€7,117 | €15,174 | 2,556 | −€1,444 |

Selecting the winner by first-half P&L alone would have chosen always selling and lost €14,786 in the second half. The two-sided model is our choice **after comparing both halves**. Its advantage still needs a prospective live test. The weekly controls from the Czech work also changed rank across periods. The directional spread model made money in all six months of the later period, the settlement model in five. The earlier neural-network result used a different market. This simulator comparison does not test a neural network. [[czech-spread-model-comparison]]

The settlement strategy earned €3.68 and €10.08 per filled MWh across the two halves. In a stress case that moved the hypothetical entry price €5/MWh against each side, recomputed fills and held settlement fixed, it returned **−€2,981** and **+€19,335**. The historical curves and prices exclude teams. This replay assumes full interior fills at 1 MW and leaves settlement unchanged. Larger size needs an auction-curve replay and live evidence of how other teams affect settlement. [Organizer market description](../../task/sf-hackathon-competition-0.4.9/02_game-description.md)

For a season closer to the January opening, the January–February 2024 subset covers 1,440 hours. With training frozen at the December 31, 2023 gate, the settlement rule filled 1,187 MWh and earned €6,751. Its worst day lost €1,648. The directional spread rule filled 1,113 MWh and earned €8,516, with a €975 worst-day loss. This is a subset of the first evaluation period. The live opening brief supplied all four providers for load, wind and solar in all 24 hours.

For these 1,440 hours we also inserted the model’s actual 1 MW bid and ask into each archived price grid. Add 1 MW demand at and below the bid and 1 MW supply at and above the ask, then recompute the organizer's crossing. Setting both orders to zero on the augmented grid reproduced all 1,440 official clearing prices. With orders included, 25 prices moved (18 up, seven down, from −€1.34 to +€2.10/MWh). We estimated 1,186 full hourly fills and one marginal sale of 0.888 MW, using eligible residual demand at our ask. Holding historical settlement fixed, P&L fell from €6,751.29 to €6,732.59. This measures the pilot’s own auction impact at 1 MW. Competing teams and settlement feedback remain the main unmeasured differences. [Curve definitions](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#day-ahead-curves)

## From preview to trading

Run these from the repository root. The commands use the saved credential, verify the active game's private archive in the local user cache and issue only reads.

```sh
uv sync --locked
uv run --locked python -m sfhackathon.strategy replay
uv run --locked python -m sfhackathon.strategy preview
```

The team runs the settlement pilot with the single-writer loop documented in the [current strategy](../../docs/operations.md). The preview refits from the historical archive each invocation. The live process reuses its fitted model across rounds. Keep the spread rule as a paper challenger for the same delivery hours. [Order operations and recovery](../../task/order-operations.md)

## First live delivery day

The opening round for January 1, 2025 filled a 1 MW buy in all 24 hours and zero sells. Our mean predicted settlement was €124.86/MWh, mean auction clearing was €87.20/MWh and mean actual settlement was €69.21/MWh. Nine buys earned money. The official completed round P&L was −€431.69. Those means use the same 24 products, with forecast reconstructed from the submitted buy limit plus its €5 buffer. In Round 2, 23 buys and zero sells filled. The first 12 released outcomes earned +€324.13. Inspect both the buy/sell mix and settlement forecast bias as later days release. [Read the official results](../../src/results.py)

## Why the January 25–29 books lost money

The official completed team results for these five simulated days show **−€17,374.61** from release `fd1e7eb`. Buy fills totaled 1,341.35 MWh and lost €42,777.37. Sell fills totaled 740 MWh and earned €25,402.76. January 26 and 27 alone filled 940 MWh of buys and zero sells. On January 27 all 23 filled hours lost money. Daily mean clearing was €100.91/MWh and settlement €60.82/MWh, while the mean of the 24 submitted quote midpoints was €131.81/MWh. The first three days lost €30,717.47 and the final two recovered €13,342.87. Each hourly quote had gone from 1 to 20 MW just as the daily settlement spread turned negative. The simultaneous change prevents assigning the loss to model version or market impact from account totals alone. [Game scoring](../../task/README.md) · [Team result fields](../../src/results.py)

### Comparing forecasts and an adaptive quote

In a frozen-model comparison at the same 1 MW, the original pilot earned €17,766 over January 1–24 and the commodity model earned €11,586. Over January 25–27 they lost €2,355 and €549 respectively. Which model ranked first depended on the period. These estimates use observed market prices and omit the live refits.

For a separate replay using the **actual submitted quotes**, shift both hourly limits by the mean forecast error from the 24 hours **ending by noon UTC on D−1**. The error is released settlement minus the midpoint of the two limits actually posted for that earlier hour. This needs a record of past quotes and their released settlement, including unfilled hours. Keep the €5 half-width, simulate a 1 MW fill strictly inside the adjusted limit, and score at observed prices. The five completed books gave the following result.

| Simulated delivery day | Gate-available correction (€/MWh) | Original quotes at 1 MW | Adjusted quotes at 1 MW |
|---|---:|---:|---:|
| Jan 25 | +8.07 | −€63 | −€368 |
| Jan 26 | −2.88 | −€504 | −€504 |
| Jan 27 | −67.02 | −€930 | +€962 |
| Jan 28 | −51.15 | +€199 | +€799 |
| Jan 29 | −68.70 | +€477 | +€616 |
| **Total, before rounding** | | **−€820** | **+€1,505** |

In separate frozen commodity-model replays, the same rule increased gross 1 MW P&L from €15,207 to €19,387 in 2024 H1 and from €41,264 to €48,870 in H2. Applied to the older pilot’s actual January 1–24 quotes, it **reduced** P&L by €2,661. Most of the five-day gain came from January 27. The rule was investigated after the losses. The price-taking replay excludes marginal fills and holds both clearing and settlement fixed. A prospective paper comparison should record a candidate book before each deadline alongside the active book, together with the timestamp of the latest settlement actually available to the process. These results provide no tested multiplier for higher MW. [Auction and release rules](../../task/data-and-timing.md)

### Coal, gas and carbon

All 731 historical delivery days had an eligible coal quote for the same maturity, dated 12 hours before the gate. Across daily averages, coal correlated +0.559 with clearing price, +0.358 with settlement, −0.041 with the scored spread, and +0.778 with gas. The strategy’s estimated coal generation cost exceeded its gas estimate on all 731 days. A binary indicator for which proxy was cheaper would have had zero variation. A coal-only contribution would require holding gas and carbon fixed in a model comparison. [Forecast features](../../src/strategy.py) · [Official quote units and maturities](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md#commodity-quote-rows)

The full-cap writer refreshed commodities **after** submitting. The cached quotes for January 25–27 had trade dates two days before delivery. On those dates the gas-plus-carbon cost proxy stayed between €57.28 and €58.11/MWh. Removing CO₂ in a three-day historical-vintage model comparison still lost money on all three days. Switching inference from the older archive vintage to the cached D−2 quotes raised mean forecasts by €5.41 on January 26 and €9.95 on January 27 in that comparison. The original live fits cannot be reconstructed exactly from the commodity cache because new prices overwrite old vintages for the same maturity. Any further attribution should retain trade date, delivery date and the quote actually used for each book. [Live cache and submission sequence](../../src/live.py) · [Gate timing](../../task/data-and-timing.md)

## Conditional limits and released spreads

On the 2024 organizer archive, we froze the model coefficients before the opening gate and scored 8,772 hours at 1 MW. The fixed provider weights had been estimated on 2023–24. The fresh-gate replay keeps the previous day’s cleared auction prices and only the realised hourly products that had ended. The 2025 comparison below freezes coefficients at the opening 2025 gate and uses released live outcomes as prices; January forecast revisions were absent from the local cache. Cash assumes full fills strictly inside the limit and no change to settlement. Each stress case moves entry against the order and recalculates eligibility.

| 2024 quote policy on the original V3 forecasts | Gross | Adverse €5/MWh | Adverse €15/MWh | Worst day |
|---|---:|---:|---:|---:|
| Original V3, fair settlement ±€4.50 | €74,945 | €37,365 | €3,132 | −€1,839 |
| Conditional limits, β = 0.50, margin €4 | €80,560 | €45,987 | −€4,596 | −€1,731 |
| Blend 25% recent spread, original limits | €87,291 | €50,890 | €8,391 | −€1,658 |
| Blend plus β = 0.25, margin €4.50 | €90,715 | €54,597 | €9,190 | −€1,793 |
| **Blend plus β = 0.50, margin €4** | **€95,656** | **€57,757** | **€7,029** | **−€1,822** |

The combined candidate scored €14,062 / €27,927 / €26,302 / €27,366 by quarter, with 12 positive months and minimum month +€469. On the 2025 replay through February 12 at 11:00 UTC it earned €17,511 against €9,298 for V3. January 25–28 contributed only €394 of the candidate total, against €75 for V3. These figures were selection inputs. They provide no realised 20 MW cash estimate.

The conditional formula assumes expected settlement changes by β times the difference between actual and forecast clearing. This yields the two limits in [Strategy notes](../../docs/team/operations-log.md). The measured covariance slope on V3’s frozen 2024 forecast errors was 0.894. The sample through February 12 gave 0.246 in the 2025 replay. We selected the proposed shrunk β = 0.50 on score; the coefficient and profitability can change by period. An independent shock to clearing at fixed settlement imposes favorable or adverse fills by construction. It cannot establish that competitors create a profitable source of noise.

Freshness also matters. Reconstructing the two first V3 books matched submitted quote midpoints to €0.00005/MWh using the available prior-day clearing prices and the previous gate’s settled outcomes. Substituting fresh released outcomes changed fair values by €5.15 and €6.38/MWh on average. The new pre-bid data read returned 48 prior-day market rows and 36 eligible realised hours in a read-only live check. Forecast fundamentals and forecast revisions on the current brief remain available separately. [Gate rules](../../task/data-and-timing.md)

### Competitor noise, risk and the February losses

At €15 adverse execution the selected candidate still lost €7,052 in Q1. In a separate 400-draw experiment with independent Gaussian auction-price noise and fixed settlement, the candidate’s mean annual advantage over V3 declined from €19,138 at a €5 noise standard deviation to €6,571 at €15 and €295 at €20. When clearing and settlement move together the result can differ substantially. Neither 20-fold scaling nor a fixed positive return from crowding was established.

V3’s official first four completed live days (February 8–11) earned +€2,626, −€16,351, −€3,982 and −€26,918 at its 20 MW quote size. A separate retrospective 1 MW replay refitted at each of those gates with available labels and currently cached quote vintages. At unchanged clearing and settlement, fresh-input V3 earned +€87, −€461, −€96 and −€293; fresh-input conditional limits plus the spread blend earned +€166, −€25, +€190 and +€1,063. The spread observations affect position size indirectly through which limits fill. These four days helped select the rule and are not a prospective test.

### Physical lags, robust fitting and outage revisions

Changing the spread model while keeping the selected execution rule gave the following frozen 2024 results. Physical-only here describes the **forecast inputs**. All four policies still use the trailing spread overlay when placing orders. The research script can set its weight to zero to remove that market signal. The DA model retains fuel levels and prior auction anchors.

| Spread forecast at 1 MW | Gross | Adverse €5/MWh | Adverse €15/MWh |
|---|---:|---:|---:|
| Retained Ridge and boosted-tree V3 spread | €95,656 | €57,757 | €7,029 |
| Physical-only lags, including 7/14/30-day and per-provider errors | €79,512 | €46,027 | −€9,131 |
| Physical lags, Huber regression and tree targets clipped to ±€120 | €74,530 | €37,292 | −€11,838 |
| Robust physical model plus repricing after correcting physical forecasts | €74,568 | €39,218 | −€11,288 |

Physical-only performed well on January 25–28 but the advantage reversed in early February. We retained the original V3 forecast fit. Pricing errors and realised fundamentals can both change in the live game. [Reproduce physical challengers](../methods/replay_physical_spread.py) · [Organizer’s data definitions](../../task/data-and-timing.md)

In the archive, 348 of 474 outages announced at least seven days before start received a later end date and none received an earlier end date. The median extension was 17h45m. These were changes to published notices; individual units’ actual return times are unavailable. A spread-model feature using extension probabilities by elapsed time, estimated on matured 2023 notices, reduced overall 2024 thermal availability MAE from 769 to 648 MW. Added to the selected policy, it earned €100,727 / €62,646 / €12,426 gross, €5 stress and €15 stress. A simpler 12-hour feature earned €98,864 / €63,071 / €10,773. Both are offline challengers. The 72-hour feature needs notice vintages for outages that recently ended, plus announcements overlapping delivery day, a four-date span across the three-date live query limit. The production brief alone cannot reconstruct it. [Reproduce the notice study](../methods/replay_planned_outages.py)

## Live V3 exposures and the bounded V4 trial

The incumbent V3 release was `f0b3bba`. From simulated February 8–28 its completed, non-void official books earned €70,128 at the then-current 20 MW side cap. From February 9–12 sells lost €60,504 on 1,600 MWh and buys earned €5,589 on 80 MWh. Then February 13–24 produced 12 successive winning days and €110,389. February 28 earned €23,838 from 24 short positions. Across these 21 days the average correlation between adjacent-hour settlement spreads was 0.834. The sample is small, but it explains why a day of nearly identical directional bets can behave like one large position.

A sizing experiment halved sells when the mean of the last 24 released hourly spreads exceeded +€10/MWh and halved buys below −€10/MWh. Revaluing actual fills proportionally at observed prices improved February 8–28 P&L from €70,128 to €86,519 and the worst day from −€26,918 to −€16,351. On February 17–28 it reduced P&L from €80,640 to €77,842. The guard cut the February 28 winner in half after a positive trailing spread preceded a −€49.66/MWh delivery-day mean. In a separate historical V4 replay it also reduced 2024 gross EUR. We left it out of the trial.

The team's V4 revision combined physical-error lags with Huber, Ridge and a winsorized boosted spread model. The spread quotes used β = 0.50, a €4 margin and a €35 maximum reach from predicted day-ahead. Replaying actual incumbent quotes and reconstructed V4 decisions on identical 1 MW hourly products gave the following results. Strict-crossing fills hold the auction and settlement fixed. Stress moves entry €5/MWh against each order and reevaluates its eligibility. Some historical commodity vintages were reconstructed from cache. V4's reported January 1–February 19 results were known when assessing it, so the February 20 onward subset is more informative.

| Period | V3 gross | V4 gross | V3 stressed | V4 stressed |
|---|---:|---:|---:|---:|
| February 13–March 1 | €6,074 | €5,826 | €3,328 | €4,195 |
| February 17–March 1 | €3,986 | €4,086 | €1,845 | €2,895 |
| February 20–March 1 | €2,623 | €2,640 | €866 | €1,695 |

V4's gross advantage on the last window shrank from €2,165 through February 26 to €17 through March 1. A prospective paper V4 book for March 2 lost €81.39 versus €108.88 for incumbent V3 at the same size. This evidence supported a two-round operational trial at 1 MW per side, with a €250 released-loss stop and automatic restoration of V3. Neither a winning replay nor a two-day pilot establishes superiority at full size. [Trial release](https://github.com/Krzysztof-Ad/SFHackathon/commit/9f4c0b83faa599851ce6844d874a93860da16203)

Both trial books cleared at a 1 MW per-hour, per-side order cap. The incumbent comparison limits were recorded at 20:33:09 and 20:34:09 UTC respectively, before either auction cleared. Shadow fills use strict crossings and the actual auction and settlement prices. They are hypothetical, while the V4 column uses complete official team receipts.

| Delivery day in 2025 | V4 official cash | V4 traded MWh | V3 shadow cash | V3 shadow MWh |
|---|---:|---:|---:|---:|
| March 6 | +€966.75 | 21 | −€1,088.11 | 24 |
| March 7 | −€465.94 | 20 | −€475.90 | 23 |
| Both days | **+€500.81** | **41** | **−€1,564.01** | **47** |

March 6 accounted for €2,054.87 of the €2,064.82 advantage before rounding. V4 bought 20 MWh and sold one; V3's shadow sold all 24 hours. The watchdog restored V3 immediately after the second accepted book. On the user's subsequent request the unchanged V4 forecast resumed with its 1 MW cap, released-loss and health fallback. The continued writer first submitted for March 10. [Guarded release](https://github.com/Krzysztof-Ad/SFHackathon/commit/ebce618b5ac127952044df3acb2fe3ba6618a8c2)

The continued trial reached its loss stop on March 10 and restored V3. See [[auction-challengers|the follow-up and challenger comparisons]].
