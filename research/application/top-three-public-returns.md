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

## Where the gap opened

Across all 41 consecutive noon releases ending October 1–November 10, the largest gap appeared when the average hourly settlement price exceeded auction clearing by more than €10/MWh. This spread is observable after delivery. It diagnoses missed upside and cannot itself trigger a bid. The table gives total euros across each group. [Daily spread and public returns](../methods/public-pattern-forward/spread-regimes.csv)

| Average settlement minus clearing | Days | Our actual V3-era account | aLLMighty | gex | Els |
|---|---:|---:|---:|---:|---:|
| Above +€10/MWh | 16 | +€39,698 | +€163,581 | +€259,792 | +€188,031 |
| −€10 to +€10/MWh | 14 | +€17,425 | −€34,642 | −€33,807 | −€89,468 |
| Below −€10/MWh | 11 | −€15,651 | −€13,533 | +€24,643 | −€42,790 |

gex also made money across the strongly negative intervals. A fixed morning long can explain part of the rising-market gap, but this second source of P&L is a reason to test forecast-dependent entries and limit prices.

### Were we flat or actively short when prices rose?

Our official fills separate these two explanations. In the 16 high-premium windows above, 78 morning products (06–11 UTC) settled above clearing. We finished **long in 29, flat in 21 and short in 28**. The buys earned €26,982 and the sells lost €24,859 in those 78 products, leaving €2,123. In the 74 positive evening products (18–23 UTC), buys earned €17,452 and sells lost €18,777. Afternoon buys, by comparison, earned €37,746 across 62 positive afternoon products. These are realized positions and cash. Identifying the high-premium windows or the profitable hours requires settlement data. [Attribution from official fills](../methods/attribute_spread_upside.py)

Repeating the count on the next 11 noon releases (November 11–21) found only two high-premium windows. Across their ten positive morning products, five finished short, three flat and two long. Their buys earned €2,102 and their sells lost €2,985. Across eleven positive afternoon products, our buys earned €17,604 and we filled no sells. A morning-buy adjustment tests only one source of our missed upside. Postponing a marginal sell needs its own gate-time signal and must recover the profits lost when a sale would have been right.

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

### Forward test of the 6 MW change to V3

During the 11 noon-to-noon intervals from October 23 noon through November 3 noon, moving one 6 MW rung to buy in the morning and sell in the afternoon earned €29,333 on paper. V3 earned €25,576 live. Reversing the two trades earned €22,496. A morning-only bid limited by forecast fair value earned €29,015. Over those identical intervals aLLMighty earned €30,133, gex €82,315 and Els lost €35,954. The €3,758 lift over V3 closed most of the gap to aLLMighty on these dates, while gex still earned €52,982 more. [Paired release cash](../methods/public-pattern-forward/v3-adjustments.csv)

The 12 complete delivery days include two half-days outside those scoreboard intervals. Over all 288 hours the morning-buy/afternoon-sell change gained €4,142 versus V3, or −€101 after charging €5 per additional MWh. The price-limited morning bid gained €4,017, kept €3,213 after that charge, and kept €2,094 after removing its best day before charges. These paper auctions hold each published settlement price fixed. The price-limited morning buy merits a further independent test as a small change to V3. [Rung replacement and preregistration](https://github.com/Krzysztof-Ad/SFHackathon/tree/0c474d4)

### Standalone copies captured before all 12 gates

All four books were saved before every October 30–November 10 deadline. The 11 complete noon-to-noon scoreboard intervals contained 264 matched hourly products. Across these hours the lower and upper queue-allocation bounds produced identical P&L. Each published settlement was held fixed when the auction was re-cleared. [Euros per matched release](../methods/public-pattern-forward/standalone.csv) · [Capture and gate checks](../methods/capture_public_patterns.py)

| Profile | Paper cash | Actual public cash for that team | Paper cash after €5 per filled MWh |
|---|---:|---:|---:|
| aLLMighty | +€35,242 | +€50,218 | +€4,687 |
| gex | +€69,538 | +€31,297 | +€36,663 |
| Els | −€4,513 | +€49,117 | −€42,932 |
| Median | +€40,586 | — | +€16,641 |
| Our V3 book | — | +€71,331 | +€43,944 |

The gex copy beat the returns of all three actual leaders, yet trailed V3 by €1,793. It beat V3 on five of eleven releases; its worst release lost €12,167 against €3,667 for V3. The median fell €30,745 short of V3 and €9,632 short of the best of the three actual rivals. None qualified for live promotion on the registered interval. The earlier October comparison also found a €51,282 loss for the same gex copy. Its high sensitivity to morning prices changed returns substantially between periods.

### Adjust V3's prices using the fitted peer exposures

For each gate, compare the median of the three estimated hourly positions with our own fitted position. A difference above +12 MW raises all native prices by €2.50/MWh, and a difference below −12 MW lowers them by the same amount, within the price bounds. The 60 MW size and spacing between rungs stay fixed. The 12 noon releases ending November 7–18 contain 288 hourly products whose books were captured at their original gates. Reinserted native cash reconciled with our actual result on every window. [Protocol and archived orders](https://github.com/Krzysztof-Ad/SFHackathon/tree/bf1bf7f/research/methods/physical_midpoint/public_gate_exposures) · [Paired release cash](../methods/public-pattern-forward/hybrid.csv)

The hybrid earned **€58,918** versus **€54,279** for native V3 and **€53,352** after reversing the adjustment. It beat native on eight releases, retained €2,017 of its lift after dropping its best release, and retained €797 after charging €5 per MWh of changed hourly net fills. Over those identical releases aLLMighty lost €24,140, gex lost €19,346, and Els earned **€121,654**. Els earned €55,003 and €36,690 on the November 16 and 17 releases, when the average settlement premium was approximately €17 and €38/MWh. Our actual gains on those releases were €18,719 and €6,644. The hybrid missed Els by €62,736 across the full comparison. Its October 1–16 replay also trailed native by €1,094. V3 remains live.

### Independent replication of the morning bid

The November 15–26 replication captured all 12 books before submission closed. Improving the outer 6 MW morning bid when original V5's physical spread forecast exceeded €5/MWh added **€4,933.78** over native V3 (€72,199.02 versus €67,265.24). The opposite change lost €2,271.69. Dropping the best day left €2,189.65; charging €5 per changed net MWh and dropping the best stressed day left €1,079.65. At €15/MWh, dropping the best stressed day gave −€1,140.35. The bids changed fills in 43 of 288 hourly products. An unconditional marketable morning bid gained more cash but changed 426 MWh against 258 MWh for the limited bid. [Gate receipts, placebo, execution and stresses](https://github.com/Krzysztof-Ad/SFHackathon/blob/28301a6/research/methods/thermal_gate/morning_limit_replication.md)

Across the two independent sets of 11 matched public releases, the morning bid earned €99,044 on paper and native earned €90,929. aLLMighty earned €57,579, gex €227,070 and Els €39,207 on those dates. The second set alone saw the bid earn €70,029 versus €65,353 for V3, €27,446 for aLLMighty, €144,755 for gex and €75,161 for Els. The separate November 14–25 registration includes a reconstruction for November 14 from gate-sealed inputs and overlaps the second test.

### How much would it cost to participate more on the field’s winning days?

For the 57 consecutive public releases ending October 1–November 26, call a broad gain a day when at least 14 of the 20 other teams made money and their median P&L exceeded €5,000. Reverse both signs for a broad loss. On 15 broad gains we averaged €4,897 versus €18,425 for the median rival. On 14 broad losses we averaged −€3,057 versus −€19,445. Seven of the 15 broadly profitable days had a **negative** average settlement-minus-clearing spread. A green board can result from profitable sales. The field’s final daily P&L is known only after bidding. [57 daily comparisons](../methods/public-pattern-forward/broad-market-days.csv)

The following are changes in paper cash from re-clearing the auctions. Reducing sells keeps the actual bids and limit prices. The 6 MW alternatives instead keep the full native V3 grid and reprice one outer rung per hour. For the physical rule this is a buy if the gate-time V5 physical spread forecast is positive and a sell otherwise. All alternatives use published settlement and hold competing orders fixed. [Sell-side scorer](../methods/price_sell_exposure.py) · [Verified auction engine](https://github.com/Krzysztof-Ad/SFHackathon/blob/e3bdc2b/research/methods/score_wider_phase.py) · [Directional scorer](https://github.com/Krzysztof-Ad/SFHackathon/blob/0c474d4/research/methods/thermal_gate/outer_rung.py)

| Change | Average lift on 15 broad gains | Average lift on 14 broad losses | Total lift in 57 days |
|---|---:|---:|---:|
| Halve each sell order’s MW | −€825 | +€824 | −€25,345 |
| Remove all sells | −€1,715 | +€1,668 | −€53,362 |
| Make one 6 MW buy marketable each hour | +€955 | −€301 | +€18,460 |
| Make one 6 MW rung marketable on the physically forecast side | +€2,810 | −€2,474 | +€29,992 |

Charging €5 per changed net MWh reduces the 57-day lift of the unconditional buy to −€21,907 and the physical rule to approximately −€10,151. The charge is a stress assumption, not an exchange fee. Both changes would have recovered a fraction of the €13,528 average gap to the median rival on broad gains. Decreasing short exposure continuously would have cost money across this longer period.

In the 72 hours from simulated December 4 noon to December 7 noon, 18 of 20 rivals earned money. The median gain was €56,044; our official return was −€19,193. Our buys lost €185 net and sells lost €19,008 net. Of the 47 positive-spread hours we finished 15 long, 13 flat and 19 short. The short positions in those hours lost €21,160. Re-clearing that exact window with half-size sells produced −€9,628; removing sells produced −€185. Queue bounds collapsed across the full 72 hours and in the longer sell comparison. The €19,008 hindsight improvement would still have left us well behind the median rival. [Official dashboard](https://hackathon.ana.secfo.dev/)

The one authorized December 5 morning trial changed six 6 MW buy limits. It earned −€14,795.13 vs −€14,223.86 for the pre-submit V3 shadow. The incremental 36 MWh cost €571.27. The single writer restored V3 at 00:03:45 UTC and the next native book was accepted at 00:04:05.589 UTC. [Verified trial and fallback](https://github.com/Krzysztof-Ad/SFHackathon/blob/82a4d8f/research/methods/thermal_gate/morning_limit_replication.md#separately-submitted-december-5-book)

### Weekly selection between V3 and the €10 physical ladder

Register December 22–January 2 inclusive before those auctions open. Use the captured V3 and V5.2 €10 ladders at 60 MW. For each of the four six-hour UTC blocks, examine the 28 delivery days ending on D−4 inclusive, split into four consecutive seven-day periods. Each week needs at least four full six-hour blocks. Keep the physical prices only when three qualifying weeks produced positive incremental cash after €5 per absolute changed net MWh, and their total across all qualifying weeks is positive. Otherwise keep native prices. Save all 480 selected quotes while the round is open. Grade against both complete alternatives and the same public releases for the three leaders. Treat missing books as gaps and distinguish earlier replay from these future books. [Rule and observer](../methods/route_physical_ladder.py)

### Complete physical book versus the three public leaders

The original untrailed V5 prices and tapered volumes were saved while all 75 corresponding 60 MW rounds were open. I verified the original book hashes, compared all 1,776 hours from September 30 noon to December 13 noon, and reconciled our actual cash with each of the 74 official scoreboard changes within €3. The original November 28 physical book was present despite a missing auxiliary V3 snapshot. Restoring that delivery day adds the two previously omitted noon releases. The following are paper physical cash and official public cash. [Consecutive release results](../methods/public-pattern-forward/full-physical-cash.csv) · [Receipt and auction checks](../methods/grade_frozen_physical_book.py)

| Noon releases ending | Full original V5 | Our actual | aLLMighty | gex | Els |
|---|---:|---:|---:|---:|---:|
| October 1–31 | €17,009 | −€33,525 | €39,814 | €197,667 | −€13,439 |
| November 1–30 | €212,094 | €147,711 | €144,317 | €221,637 | €146,723 |
| December 1–13 | €284,680 | €34,191 | €88,012 | €133,808 | €219,807 |
| All 74 | **€513,783** | **€148,377** | **€272,143** | **€553,113** | **€353,091** |

The €365,407 gross increase over actual shrinks to €40,741 when charged €5 per changed net MWh (64,933 MWh). In October and November separately the stressed increases were negative. Holding rival returns fixed, the gross difference would have put us about €1,391 below third on December 13. Peak-to-trough drawdown rose from €84,083 actual to €157,008 paper, the worst single release lost €44,799, and 43 of 74 releases beat actual. Queue bounds yielded the same cash. Published settlement is held fixed; a separate sensitivity applying a €0.01843/MWh settlement decrease per additional signed MW still gives a €304,995 increase. The simulator's true response to a substantially different team book is unknown.

**Evening timing.** Replacing only 18–23 UTC with the original physical book gained €290,795 over the exact native V3 control across those 74 releases. €213,068 remained after €5 per changed net MWh. As a check on choosing the best-looking time block, the same rule added €22,250 on the earlier 61 evening blocks, falling to −€34,870 after the charge. Across the next nine noon releases ending December 14–22 it lost €9,102 before charges and €17,938 after charges. A separately registered 12-book test runs December 29–January 9. [Earlier, discovery and later daily cash](../methods/public-pattern-forward/evening-physical-lift.csv)

**Two physical rungs per side.** Copying two physical limit prices at 6 MW each into the existing ten-row V3 book gained €12,201 over native, retaining €1,008 after the €5 stress. The mixed prices touched or crossed in 1,061 of 1,776 hours, causing the rule to use native prices in precisely the hours that contained €330,513 of the pure model’s uplift. Using this construction would give up most of the effect we wanted to capture. [Exact mixed construction and forward registration](https://github.com/Krzysztof-Ad/SFHackathon/tree/31c0164/research/methods/thermal_gate)

### Year-end losses and same-auction corrections

Over the 48 hours ending December 31 noon, V3 bought 36 MWh and sold 805.4 MWh. It earned €1,365 from buys and lost €19,318 from sells. Its reconstructed predictions averaged €82.88 for clearing and −€7.93 for the settlement premium, versus €84.57 and +€22.82 realized. The wrong-sign premium accounted for most of the €32.44/MWh error in the quote midpoint. The original physical book on those hours would have earned €3,318 versus V3’s −€17,953. The full V5.2 ±€10 book earned −€16,985 and the smaller 8+2 mix earned −€18,623. Moving only two ranks per side did little during that specific loss.

Raising native sell limits until the best ask clears the physical day-ahead estimate by €4.50 when the physical spread is at least −€5 would have recovered €7,295 in the same 48 hours. From October 1 through November 30 the identical rule lost €10,167 versus native; it gained €954 across January 1–8 but lost €4,596 there after charging €5 per changed net MWh. Moving both sides up together gained €362 in those January days before charges. The year-end improvement does not justify turning either correction on continuously. [Exact re-clearing rule](../methods/price_clearing_anchor.py)

The weekly selector froze 11 of its 12 December 22–January 2 books. Its last capture missed the January 2 gate after an HTTP 429. On the eleven captured days the selector earned €25,856 versus −€9,443 for native and €54,640 for the full ±€10 V5.2 adjustment. €24,567 of its €35,299 lift remained at €5 per changed MWh and €3,101 at €15. On the ten common noon releases the selector earned €19,461, native −€12,538, and the three leaders €111,049 to €185,201. In retrospective day-block tests it lost €15,848 in August 28–September 30, gained €16,194 in October 1–November 3, and lost €6,337 in 29 available November 13–December 12 books. [Gate-verified daily selector cash](../methods/public-pattern-forward/weekly-router.csv)

The full evening-only physical strategy trailed V3 by €5,337 on its twelve registered December 29–January 9 books. One official January 6 trial earned €6,355.39 versus €6,978.65 on the frozen V3 shadow. The watchdog restored V3 and its next ordinary book was accepted January 7. [12-day paper comparison](https://github.com/Krzysztof-Ad/SFHackathon/blob/2b7d8e7eda584170f43ae84be862d7f10da078b2/research/methods/physical_midpoint/evening_v5/forward/README.md) · [Official live reconciliation](https://github.com/Krzysztof-Ad/SFHackathon/tree/b6d702c5f4ac6cf3d422ab46b69f2251862d0291/research/methods/physical_midpoint/evening_v5/actual_jan06)
