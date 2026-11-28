# What the leading teams’ returns reveal

At simulated October 16 noon, aLLMighty aLLMonds had €1,590,306, gex €1,422,997, Els Quantre Fantàstics €1,276,656 and our team €998,470. From September 30 noon, the three had gained approximately €115,393, €178,839 and €75,454 respectively while our team lost €40,648. The scoreboard publishes aggregate results; the organizers publish our fills and combined market curves. Several different order books can generate the same public return. [Official board](https://hackathon.ana.secfo.dev/) · [Game rules](../../task/README.md)

## Which exposures repeat?

Fit morning, afternoon, evening and overnight spread sensitivities using 25 earlier public release intervals ending by September 30 noon. Compare the coefficients with what actually happened over the next 16 release intervals, through October 16 noon. Each interval covers one or two days. Our own fills reconcile to its observed change in score within €3. A +40 MW morning sensitivity means the fitted account earns about €40 more when one morning product’s settlement-minus-clearing spread is €1/MWh higher, holding the other block sums fixed. The realized spreads used to explain these returns become observable after bidding. [Panel, predictions and uncertainty estimates](https://github.com/Krzysztof-Ad/SFHackathon/tree/6b2b726/research/methods/physical_midpoint/public_exposures)

| Team | Morning exposure, earlier fit / October refit | What held up in October |
|---|---:|---|
| aLLMighty aLLMonds | +44 / +37 MW | Four time blocks explained 23% of held-out return variation. The earlier afternoon short switched to positive in the October refit. A separate mix of frozen physical-price and V3 books and simple directional benchmarks explained 52%. |
| gex | +51 / +55 MW | The morning exposure repeated most closely. Time blocks reduced mean absolute daily error from €21,145 to €16,724, explaining 32% of held-out variation. The strategy-book mixture performed worse than a simple long exposure. |
| Els Quantre Fantàstics | +41 / +38 MW | The four-block model failed to generalize (held-out R² −0.19). The strategy-book mixture explained 58% of return variation. It assigned most weight to the physical benchmark; the actual forecasts and holdings remain unknown. |
| 2Good2BeTrue | +16 / +6 MW | Our sensitivity to positive morning spreads was below the field median (+44 / +25 MW). Sixteen of 21 teams had positive morning sensitivity in both periods. |

The style comparison fits nonnegative weights with total weight at most one, plus a daily intercept, to returns per day. The candidate strategy benchmarks use their own re-cleared prices and fixed published settlement. Long, short and time-block benchmarks use the published spread at a hypothetical 60 MW. Those latter marks omit the price impact of a rival changing its book. The fit describes similarities to known exposures; it cannot determine that a rival runs our model. Sampling intervals for the leading two teams’ improvements from the time-block model include zero. [Attribution code](../methods/attribute_public_returns.py) · [Time-block estimates](https://github.com/Krzysztof-Ad/SFHackathon/tree/6b2b726/research/methods/physical_midpoint/public_exposures)

## What we tested in our book

- **Morning buys and afternoon sales.** Move one 6 MW outer rung to a marketable limit in each selected hour and leave all other orders native. Relative to V3, this lost €3,315 in July 31–August 25 and €712 in August 26–September 9. September 10–October 15 gained €7,992, falling to −€4,565 with a €5 charge per additional MWh. The winning leg switched from mornings in September to afternoons in October. The October 23–November 3 comparison was registered before those gates.
- **Physical forecast agreement.** Tightening only the side endorsed by both physical forecast signs gained €35,839 versus native September 10–30, then lost €21,704 versus native October 1–8. Tightening both sides throughout added €58,689 in the first period and lost €30,927 in the second. [Execution scorer](../methods/grade_tight_side.py)
- **Capped V5 direction.** On the twelve preregistered October 8–19 days, native earned €757. The symmetric €5 move lost €24,089. Relative to native, upward-only lost €11,940 and downward-only lost €12,905. No direction earned promotion. [Preregistration and underlying gate rule](midnight-60mw.md#october-819-directional-price-test) · [Paired scorer](../methods/grade_capped_direction.py)
- **October 9 live execution trial.** Full-day tighter V3 limits earned €11,033.53 against €7,553.90 for the exact pre-submit V3 shadow, a €3,479.64 lift. The trial filled 540.00 MWh versus 332.11 MWh. Charging €5 per additional MWh leaves €2,440.21. The single writer restored standard V3 after acceptance. The October 1–8 losses above argue against applying this change on every round. [One-book release](https://github.com/Krzysztof-Ad/SFHackathon/tree/035ce9b296f28e76bcb819c36d41796b3f8e7828) · [Verified grade](https://github.com/Krzysztof-Ad/SFHackathon/blob/e3bdc2b/research/application/first-wider-phase-grading.md#separately-submitted-october-9-full-tight-span-trial)

## Prospective attempt to trade the inferred profiles

Register October 30 through November 10 inclusive. For each of the three teams, express the four signed MW coefficients estimated through September 30 as marketable hourly orders. A fourth profile trades their blockwise median (+6.84, +43.62, −4.03, +18.07 MW). These are four standalone alternatives. None receives the daily intercept fitted to public returns. Save exact SDK orders while each round is open. After settlement remove our actual book from the public curves, reconcile its reinsertion, add each alternative and re-clear. Compare cash, turnover, a €5/MWh adverse charge and equal-price allocation bounds. Compare all three actual teams, our incumbent and all four alternatives on the exact same released windows from October 30 noon through November 10 noon. Report gaps. Test whether the median beats all three on the common interval and remains profitable with the adverse charge before considering a live replication. [Executable profiles](../../src/public_pattern.py)

### Could we actually earn the leaders’ returns?

Using the earlier fitted positions as legal marketable orders gives a different answer from a regression with a daily intercept. We removed our book, checked that adding it back reproduced the official clearing prices and fills, and then cleared each proposed book separately. The following are cumulative euros across the same 16 noon releases, October 1–16. The physical-feature variant also uses the gate’s forecast spread and hourly clearing estimate relative to the day’s median. Each feature-conditioned hourly position is bounded by the auction cap. Its daily regression intercept is excluded from trading cash.

| Profile | Actual team | Fixed six-hour profile | Profile using gate forecasts |
|---|---:|---:|---:|
| aLLMighty aLLMonds | +€115,393 | +€3,158 | +€56,148 |
| gex | +€178,839 | −€51,282 | −€10,752 |
| Els Quantre Fantàstics | +€75,455 | −€85,362 | −€47,451 |
| Hourly median of the three | — | −€51,106 | −€7,721 |

Our actual book lost €40,649 over these releases. Even the best gate-conditioned copy trailed the lowest of the three actual scores by €19,307. The best-looking static exposure by itself did not account for the leaders’ earnings. [Re-clearing method](../methods/score_public_patterns.py) · [Public training and evaluation panel](https://github.com/Krzysztof-Ad/SFHackathon/tree/6b2b726/research/methods/physical_midpoint/public_exposures)

On the first six genuinely forward scoreboard releases ending October 24–29 noon, adding the 6 MW morning-buy/afternoon-sell pattern to V3 earned +€1,347, compared with −€2,480 actual. The three fixed leading teams earned +€43,812, +€92,542 and +€6,484. The price-limited morning buy earned +€511. All comparisons use the same published settlement on each product. Rival responses and changed settlement are outside this counterfactual.
