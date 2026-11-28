# From the briefing to an auction bid

The first useful result is a bid whose score the team can calculate by hand. A model can wait until that calculation agrees with the official example. Second Foundation's [[sf-quant-hackathon-2026|public announcement]] confirms auction bids and intraday evaluation. The policies below are conditional on the participant briefing.

## Read one order from submission to settlement

| Find in the briefing or example | Why it changes the strategy |
|---|---|
| Product, delivery window, team endowment, permitted sides, quantity units and limits | A flat trader can sometimes abstain. A producer with an assigned delivery still has exposure at zero bids. A 1 MW order for 15 minutes represents 0.25 MWh. |
| Decision cutoff and data visible at that moment | Auction results, later rounds, revised weather and intraday trades may be known only after the bid is locked. If the event supplies anonymized variables, first establish their release sequence. |
| Admissible bid price, ticks, quantity steps, allocation on a tie, payment and own-price impact | A generous buy limit can raise fill probability. Under uniform clearing the payment can be below the limit. Under pay-as-bid the limit itself can become the payment. See [[call-auctions]]. |
| Intraday reference, window, currency, fees, residual quantity and close-out | A last trade, a volume-weighted index, a second auction and an actual order-book exit yield different payoffs. Write down what happens if no trade occurs. |
| Score aggregation, losses, penalties, tie-breaks and reset between rounds | A cap per round changes sizing. An aggregate loss or delivery constraint across quarters couples decisions that otherwise look independent. |

**A one-order reconciliation.** Under an illustrative uniform-price rule, bid to buy 4 MW for a quarter with an €86/MWh limit. If half clears at €80/MWh, the position is +0.5 MWh. With an intraday mark of €90/MWh and an all-in fee of €1/MWh accepted, the contribution is **+€4.50**. If the same fill is charged the submitted €86, it earns **+€1.50**. A rejected discretionary order contributes zero under these assumptions. With a procurement obligation the rejected quantity may still cost money. Reverse the sign of the position for a sale. Work through an organizer example for a buy, sell and rejection before assigning a strategy score.

## Choose a baseline that can legally act

1. **For a flat portfolio with automatic index settlement**, score a zero bid, a constant permitted side at the minimum size, and the sign of last week's spread for the same delivery interval. These answer three different questions: whether to take risk, whether there is an unconditional premium, and whether the pattern recurs. Use both constant sides if permitted. The [[spread-baseline-replay|19-day Czech replay]] compares all four choices. In that sample, the lag rule made money before costs and still finished behind always selling.
2. **For a producer or buyer assigned a volume**, compare a fixed sale or purchase schedule with the policy's **total** revenue or procurement cost. Include fallback supply, the residual settlement and any physical income. A pure trading P&L can reward a hedge for abandoning its original obligation.
3. **If the task scores price predictions directly**, use the published loss. Compare an interval-specific seasonal forecast and the last observation actually available at the cutoff. Check mean absolute error in €/MWh for point estimates and pinball loss by quantile for a quantile task. A percentage error divides by a near-zero price and can distort comparisons. [Lago et al., 2021 open day-ahead benchmark](https://doi.org/10.1016/j.apenergy.2021.116983)
4. **If teams must exit through a continuous market**, a side and a price forecast are only the beginning of a policy. Compare an immediate executable close-out with delayed execution for the same required volume and deadline. A simulator fill log or contemporaneous bid, ask and depth can support that comparison. Published averages alone support only a mark-based experiment. [EPEX description of continuous indices](https://www.epexspot.com/sites/default/files/sites/annual-report-2020/innovation/indices-signals-with-purpose/)

## Decide what to submit

For a discretionary buy, let each historical or fitted scenario contain the auction clearing outcome, accepted MWh, payment, and later mark. Score each candidate bid by averaging **accepted MWh × (mark − payment − all-in unit cost)** across the same scenarios. For sells reverse the price difference. If there is a manual exit, replace the mark with proceeds achievable for the filled size and settle residuals separately. Start with a tiny grid of legal prices and quantities including zero, and reject candidates that violate portfolio limits. Forecast the auction and mark jointly when both are unknown. Using the realized auction as an input before it clears leaks the entry price. [[finance-to-power]]

Predicting the more likely direction can lose money. Suppose the auction buy earns €4/MWh 80% of the time and loses €30/MWh 20% of the time. Its expected gross margin is **−€2.80/MWh**. A probability threshold of 50% would buy. A spread estimate weighted by the magnitudes would abstain if zero is allowed. A single weather front can expose a dozen positions to the losing state together. Cap aggregate exposure to that scenario alongside per-interval limits.

**When there is uncertain physical output, the optimal bid may be a quantile.** Suppose a producer commits a quantity at a known auction price A, sells surplus at L, and covers shortfalls at H, with L < A < H. One additional committed MWh gains A − L if output exceeds the commitment and loses H − A if output falls short. Under a continuous output distribution and risk-neutral scoring, the break-even commitment is the output quantile at (A − L) / (H − L). For €60 surplus, €80 auction and €140 replacement that is the **25th percentile**. More expensive shortfalls favor a conservative commitment. If replacement prices rise precisely when generation is low, use joint price/output scenarios. These assumptions describe a hypothetical two-price exercise, with Czech settlement covered in [[imbalance-and-flexibility]]. [Original study of quantile bidding for wind generation](https://onlinelibrary.wiley.com/doi/full/10.1002/we.1531)

## Evaluate an improvement before relying on it

| Step | Evidence to keep |
|---|---|
| Split by information time | Train on earlier **complete delivery days or rounds**. Refit and advance forward. Exclude any training label that had yet to settle by the next decision. Keep the last block untouched through model and threshold selection. |
| Compare on identical opportunities | Record the same product universe, information cutoffs, constraints and scoring code for every policy. Fit preprocessing inside each training block. If data are sparse, pool adjacent time slots or use a weekday/weekend grouping decided on the training set. |
| Measure value in the organizer's units | Retain the official score and its difference from baseline **by day**. Also record submitted and accepted MWh, fraction filled, fees, cumulative net P&L, worst day, peak-to-trough drawdown and largest open exposure. A direction hit rate is diagnostic. |
| Attribute the change | Start with calendar and lagged prices. Add one family, such as a timestamped residual-demand forecast, then measure how both prediction error and net score change. Compare fixed size with risk-based sizing to distinguish signal quality from exposure. |
| Try plausible adverse cases | Apply a worse execution price, smaller allocations, correlated price spikes, delayed forecasts, negative prices and missing intraday marks as allowed by the rules. Recompute results without the best day. Use whole days or weather episodes for uncertainty estimates because adjacent quarters share shocks. |
| Decide | Retain a more complex policy if the improvement survives the chosen holdout and realistic settlement assumptions. If it depends on one exceptional day or an unknown fill rule, show both outcomes when explaining the strategy. |

One practical four-person split is to assign ownership of the rulebook and scorer, the timestamped dataset, the baseline and challenger forecasts, and the bid/position logic. Rejoin after the first reconciled round and compare actual acceptance and residuals with the model. This division works with files, a manual interface or an API.
