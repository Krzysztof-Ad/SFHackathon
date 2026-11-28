# Which price-only methods held up across Czech auction-to-intraday markets?

**Keep both the four-week mean and last week’s spread for the same delivery quarter. Their rankings reversed in November.** In an August–October 2026 walk-forward comparison, the four-week rule earned the highest simulated net score and had the lowest mean absolute forecast error. In a subsequent 24-day check it lost money, while the simpler weekly rule finished first. For a team given only price history and an intraday index, these are two inexpensive benchmarks to beat. The study uses published Czech prices, assumed full acceptance and settlement at an index. It does not establish an executable return. [OTE 2025 archive](https://www.ote-cr.cz/en/statistics/yearly-market-report?date=2025-12-31) · [OTE 2026 archive](https://www.ote-cr.cz/en/statistics/yearly-market-report?date=2026-11-28)

The subsequent [[czech-adaptive-strategies|strategy comparison]] adds robust, adaptive and volume-constrained alternatives, including a new January–July evaluation. It also tests scenarios in which the later price comes from a different [[czech-settlement-sensitivity|settlement market]].

## How the market moved

Across **8,544 matched 15-minute intervals on 89 delivery days**, the correlation of the auction price with the later intraday weighted average was **0.918**. Yet the buyer's spread (intraday minus auction) ranged from **−€67.41 to +€82.14/MWh** between its first and 99th percentiles. Its median was only +€1.66/MWh. A model can predict the broad shape of both prices and still miss the sign or size of the trade that matters. Negative prices occurred in 115 auction quarters and 155 intraday marks. Use differences in €/MWh when prices cross zero. [Data and reproduction script](replay_spread_models.py)

| Prague delivery starts | Mean auction €/MWh | Mean intraday €/MWh | Mean buyer's spread €/MWh |
|---|---:|---:|---:|
| 00:00–05:45 | 150.40 | 153.61 | +3.21 |
| 06:00–11:45 | 153.82 | 156.30 | +2.48 |
| 12:00–17:45 | 114.06 | 120.16 | +6.10 |
| 18:00–23:45 | 206.45 | 203.17 | −3.28 |

Evening electricity was the most expensive on average, yet buying it in the auction and marking it intraday **lost** money on average. These rows describe the observed period and cannot attribute the pattern to solar, outages or congestion. Cheap solar hours and evening ramps are hypotheses to test with forecasts available at the gate. Pooling all hours would discard a difference the slot baseline can learn. Over a later November window, the fixed seller did substantially better than the fixed buyer. Neither sample supports a permanent directional bet. [[spread-baseline-replay]] · [[market-watchlist]]

## Same inputs, gates, sizes and costs

Buy 1 MWh when the estimated spread exceeds €2/MWh, sell 1 MWh when it is below −€2/MWh, otherwise abstain. The fixed-side controls act every eligible quarter. The primary cost assumption is €2 per accepted MWh for both legs combined. The €10 column reprices the **same trades** under a more expensive exit. Values are rounded to euros. MAE is spread forecast error in €/MWh on all eligible quarters, including abstentions.

| Policy | MAE | MWh traded | Gross € | Net at €2 | Net at €10 | Worst day at €2 |
|---|---:|---:|---:|---:|---:|---:|
| Flat / zero spread forecast | 20.75 | 0 | 0 | 0 | 0 | 0 |
| Always buy | — | 8,544 | 18,153 | 1,065 | −67,287 | −3,371 |
| Always sell | — | 8,544 | −18,153 | −35,241 | −103,593 | −5,302 |
| Same quarter, seven days ago | 29.07 | 7,824 | 19,705 | 4,057 | −58,535 | −2,899 |
| **Four-week slot mean** | **19.95** | 7,227 | **58,030** | **43,576** | −14,240 | −797 |
| Ridge regression | 20.07 | 6,586 | 52,038 | 38,866 | −13,822 | −1,169 |
| Histogram gradient boosting | 20.28 | 6,738 | 49,267 | 35,791 | −18,113 | **−659** |
| Small neural network, 60-epoch cap | 21.12 | 7,041 | 43,989 | 29,907 | −26,421 | −1,894 |
| Same network, 240-epoch cap, follow-up | 22.11 | 7,278 | 36,377 | 21,821 | −36,403 | −1,575 |

The slot rule netted **€14,249 in August, €15,860 in September and €13,467 in October** at the lower cost. Its gross break-even cost over the positions taken was about €8.03/MWh. Ridge beat the slot rule on 41 of 89 individual days, and the 60-epoch neural model did so on 24. The slot rule beat ridge by an average €52.93/day. A paired resampling of contiguous seven-day blocks gave a central 95% range of €9.22 to €95.73/day for that average (10,000 draws, seed 17, 89 days per draw, no block crossing missing dates). That range describes sampling variation within this autumn period. It leaves uncertainty about other seasons, prices and fills. An actual decision on size would also need collateral, correlated positions, available depth and the value of any rejected orders. [Calculation](replay_spread_models.py)

## Did the ranking survive the move into November?

The archived workbook had complete auction and intraday prices through **25 November**. After inspecting the primary comparison, we applied the same inputs, monthly refit, hyperparameters and €2 trade hurdle to the available November data. This is a follow-up on a period partly familiar from the earlier [[spread-baseline-replay|19-day replay]]. The common feature requirements omit 1 November because its seven-day lag falls on a clock-change day. That leaves **2,304 quarters on 2–25 November**, with 34,848 training rows for the 1 November refit.

| Policy | Spread MAE €/MWh | MWh traded | Net at €2 | Net at €10 | Worst day at €2 |
|---|---:|---:|---:|---:|---:|
| Flat / zero forecast | 26.04 | 0 | €0 | €0 | €0 |
| Always buy | — | 2,304 | −€19,248 | −€37,680 | −€5,175 |
| Always sell | — | 2,304 | €10,032 | −€8,400 | −€4,111 |
| **Same quarter, seven days ago** | 30.92 | 2,161 | **€17,437** | **€149** | −€1,188 |
| Four-week slot mean | 27.24 | 1,972 | −€1,262 | −€17,038 | −€3,580 |
| Ridge regression | 26.17 | 1,727 | €1,837 | −€11,979 | −€2,659 |
| Histogram gradient boosting | 26.54 | 1,867 | −€1,398 | −€16,334 | −€2,288 |
| Small neural network, 60 epochs maximum | 27.85 | 2,001 | €2,730 | −€13,278 | −€1,346 |
| Same network, 240 epochs maximum | 29.63 | 2,012 | €3,899 | −€12,197 | −€1,387 |

The Czech market changed materially. Median buyer's spread moved from +€1.66/MWh to **−€9.88/MWh**. All four six-hour groups had negative mean spreads and neither price series went negative. The weekly rule had the largest mean absolute spread error yet earned the most at both tested costs. Its €149 at the higher cost amounts to less than €0.07 per traded MWh beyond that cost. The 19-day study favored always selling over its weekly rule. Its window was 9–27 November, and it traded every nonzero weekly signal. Here a €2 forecast hurdle applies, with different start and end dates. Both date range and policy matter.

**Decision for the team.** Run the same-slot mean, last-week spread, always-buy, always-sell and no-trade policies through the actual scorer. Judge challengers by daily cash differences across multiple regimes. A decision to shorten the averaging window or switch policies based on recent losses is itself a new strategy that needs an untouched future period.

## What this says about training a neural network

The original neural model hit its 60-epoch cap on each monthly fit. As an explicitly **post-comparison sensitivity**, the same specification and seed were allowed up to 240 epochs. Two of the three fits also reached the higher cap. Extra training worsened both primary-period spread MAE and net score. On the November follow-up, the longer fit earned more euros despite higher MAE, and both neural variants still trailed the weekly rule. This tests one small per-quarter feedforward architecture with price-only features and one seed. The remaining question is whether a shared daily-curve model with pre-gate weather and load forecasts can improve the bids. A fair next comparison gives those same extra inputs to the slot-adjusted regression and trees. [[forecasting-and-neural-networks]]

## Reproduce the comparison

- Download the two OTE V0 markets/RRD archives and extract their English workbooks. Use the first quarter-hour block in each sheet. On **DAM**, column D is the marginal CZ price. On **IM (EUR)**, column J is the weighted price for standard contracts. This mark aggregates the relevant standard trading into each delivery quarter. It differs from a final trade, an EPEX ID3, an ID auction clearing price and an offered resale price. The source versions are retrospective downloads. Intraday benchmark revisions and historical ingestion delays have not been reconstructed. [2025 ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2025/Annual_report_2025_V0_markets_RRD.zip) · [2026 ZIP](https://www.ote-cr.cz/pubweb/attachments/62_162/2026/Annual_report_2026_V0_markets_RRD.zip)
- Start on 1 October 2025, after adoption of quarter-hourly Czech day-ahead delivery. Hold out August, September and October 2026, designated before fitting models. The script reports November separately. At the start of each month refit on all eligible rows through **two calendar days earlier**. Monthly training counts are 26,304, 29,280 and 32,160. Within the test month the model weights are fixed. Its lagged features and the slot rule update using newly available past days. Omit clock-change days from the panels, and require all lag inputs on a common set of rows. This eliminates 25–27 October from scoring. It leaves 89 of 92 possible delivery days. The study makes no claim about the omitted quarters.
- The slot mean uses the same local delivery quarter over calendar days D−29 through D−2, requiring 20 valid observations. The learned models see that mean, the known D−1 **auction** price, spreads for D−2 and D−7, quarter index, three daily sine–cosine pairs, and a weekend indicator. They never see the D−1 **final intraday spread** as a full-day feature or either D price when deciding D's bid. The feature set intentionally omits weather, fuel, order-book and congestion data.
- Ridge uses standardized inputs and penalty 10. Boosting uses squared error, 15 leaves, at least 40 samples per leaf, 100 iterations and learning rate 0.05. The neural model uses two ReLU layers of 32 and 16 units, scaled inputs and target, Adam, batches of 256, L2 penalty 0.01 and seed 17. There was no search for the best features or hyperparameters on the holdout. The primary study covers one market design and three evaluation months. The ranking applies to these policies, costs and settlement assumptions.
- Point the [companion script](replay_spread_models.py) at the extracted files in year order. The run used Python 3.9, NumPy 2.0.2, pandas 2.3.3, openpyxl 3.1.5 and scikit-learn 1.6.1. The 2026 annual workbook is updated in place. SHA-256 for the two extracted workbooks used here starts with `f8c9a6845473cf4a` (2025) and `a6d832b38a850726` (2026).

```bash
python3 research/methods/replay_spread_models.py Annual_report_2025_V0_markets_RRD.xlsx Annual_report_2026_V0_markets_RRD.xlsx
```
