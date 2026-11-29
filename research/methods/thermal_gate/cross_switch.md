# Using the full physical ladder when the two-rung mixture would cross

This paper rule trades the entire original untrailed V5 ladder only when inserting its third and eighth most aggressive prices into V3 would make the book cross or touch. All other hours retain native V3. Its reverse uses full V5 in the complementary hours. This selects whole 60 MW ladders with the original tapered quantities. The mixed book itself is never submitted. The gate signal depends only on signed original prices. Earlier simulations replay the decision after the event on preserved predeadline source books. A dedicated confirmation was required for the prospective cohort. [Exact re-clearing and intervals](cross_switch.py) · [Original two-rung construction](mixed_two.py)

| Official noon cuts | Count | Native | Full V5 | V5 on crossing | Gain over native | Complement gain | Gain excluding best cut | Worst relative cut | €5 stress | €15 stress |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Earlier, through September 30 | 26 | €327,859 | €657,733 | €555,172 | +€227,313 | +€102,561 | +€141,408 | −€72,164 | +€48,739 | −€308,408 |
| Discovery, October 1–December 13 | 74 | €145,468 | €513,783 | €475,981 | +€330,513 | +€37,802 | +€239,307 | −€65,561 | +€68,654 | −€455,064 |
| Later, December 14–24 | 11 | €38,099 | €45,833 | €47,047 | +€8,948 | −€1,215 | −€15,075 | −€28,604 | −€26,608 | −€97,721 |
| December 25–30 update | 6 | €2,473 | €97,823 | €87,306 | +€84,833 | +€10,517 | +€46,579 | +€2,757 | +€64,042 | +€22,461 |

Official noon cuts have uniform 24h intervals from September 30 onward. The earlier comparison contains longer intervals where consecutive public snapshots were farther apart. The three fixed rival returns were gex €546,184, aLLMighty aLLMonds €659,021 and Els Quantre Fantàstics €412,766 in the earlier sample. During discovery they earned €553,113, €272,143 and €353,091. During the later eleven cuts they earned €65,182, €74,059 and €83,874. During the six following cuts they earned €145,008, €98,667 and €138,769. Cross-only beat two of these three teams in the earlier and discovery samples and none during either December follow-up. Adverse stress charges the stated euros against each changed net MWh. The largest recent gains depended on long positions. The portions of the crossed-hour gain attributable to higher/lower physical bids were +€334,061/−€3,548 in discovery, −€8,821/+€17,770 on December 14–24, and +€84,624/+€209 on December 25–30. [Full paired cash, stress and drawdown](cross_switch_historical.csv)

The December 30 registration was 1.057 seconds after the planned opening and its first book was independently sealed before the deadline. That date remains exploratory. Before the December 31 opening and the December 30 outcome, the primary forward cohort was fixed at twelve unopened delivery dates, December 31 to January 11. The observer verifies the original V5 and native hashes and obtains an open-round server timestamp after saving the full grid. Missing receipts and unreleased outcomes are excluded explicitly. Run `cross_switch.py watch` for capture and `cross_switch.py forward` to regenerate paired results. [Primary registration](cross_switch_registration.json)

## Native losses in the 48 hours ending December 31 noon

V3's fair midpoint averaged €74.96 against an official €84.57 clearing price and €107.39 settlement. Its midpoint was below clearing in 46 hours and below settlement in 41. The V5 DA forecast averaged €85.07 while its untrailed physical spread forecast averaged −€0.68, against the realized premium of +€22.82/MWh.

| Frozen book | Buy MWh | Sell MWh | Cash | Difference from V3 |
|---|---:|---:|---:|---:|
| Native | 36.0 | 805.4 | −€17,953 | — |
| V5.2, ±€5 | 60.0 | 815.8 | −€19,428 | −€1,475 |
| V5.2, ±€10 | 144.0 | 870.0 | −€16,985 | +€968 |
| Two mixed prices | 36.0 | 818.3 | −€18,623 | −€670 |
| Full original V5 | 573.1 | 822.3 | +€3,318 | +€21,271 |
| Full original V5 on crossed hours | 564.1 | 815.9 | +€6,549 | +€24,502 |

Full V5 gained on greater buying in a subset of hours while aggregate gross selling remained near its previous level. December 31 at 07 UTC changed from flat to +60 MWh, adding €4,748. At 10 UTC the position went from −24 MWh to +60 MWh, adding €4,028. The cross-only rule changed 827 MWh across 18 of the 48 hours and retained +€20,369 under the €5 sensitivity. Cross-only in this diagnostic is reconstructed for December 29–30 on separately sealed underlying books, with a dedicated primary capture beginning December 31.

Reconstructing each original V3 center with the pinned training and data vintages matched the submitted midpoint within €0.000050/MWh on all three included delivery dates. V3 predicted an €82.88 auction and a −€7.93 settlement premium over the exact 48 hours. The corresponding errors were −€1.69 for auction and −€30.75 for premium. The sign and magnitude of V3's settlement forecast explain most of the undervaluation. Run `spike_audit.py 2025-12-29 2025-12-30 2025-12-31 --components OUTPUT.parquet` and select December 29 noon inclusive through December 31 noon exclusive. [Pinned V3 decomposition](spike_audit.py)

## The complete forward cohort

All twelve December 31–January 11 books received dedicated open-round confirmation. Across the twelve delivery days, native earned €83,940, full V5 €65,704, cross-only €31,045 and the complementary rule €118,599. Cross-only lost €52,896 versus native, with −€104,047 after a €5 adverse movement per changed net MWh and −€206,351 at €15. Its worst day underperformed by €62,839, and removing the best day leaves −€90,473. The gate selected 180 upward crosses that added 9,992 net MWh and lost €57,603. Seven downward crosses made €4,708.

On the eleven shared noon intervals native earned €71,853, full V5 €8,336, cross-only −€17,612, and the complement €97,801. Gex earned €23,662, aLLMighty aLLMonds −€53,585, and Els Quantre Fantàstics −€47,074. Native beat all three and cross-only beat two. The matched reverse added €25,948 to native, or €17,790 after €5 stress. The registered directional change performed substantially worse than native despite its earlier gross advantage. [Locked forward summary](cross_switch_forward.csv)
