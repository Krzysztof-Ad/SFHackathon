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

The team runs the settlement pilot with the single-writer loop documented in the [current strategy](../../current.md). The preview refits from the historical archive each invocation. The live process reuses its fitted model across rounds. Keep the spread rule as a paper challenger for the same delivery hours. [Order operations and recovery](../../task/order-operations.md)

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
