# When should V3 change its hourly MW?

## Forward paper decision

Recorded on November 28, 2026, before the simulated July 13 bidding window. The first prospective single-row sample is July 13–24 inclusive. Score every one of those 12 dates, including no-change dates. Keep pinned V3's buy and sell prices. For each hourly product, compare the sign of the last 24 released hourly settlement-minus-clearing spreads' mean with the sign of the direct hourly spread forecast (`sp4`) in the frozen gate capture. Require 24 valid spread pairs. If both are positive, bid 20 MW to buy and 10 MW to sell. If both are negative, bid 10 MW to buy and 20 MW to sell. For disagreement, zero or missing evidence, keep 20/20. Apply the round brief's actual limits. A 10-row phase uses a separately specified native-ladder experiment.

Use the predeadline thermal capture and the recorded V3 book for each round. Compare against 20/20 V3 and a 15/15 control during the same agreement hours, 20/20 otherwise. Report cumulative EUR, paired daily wins, worst day, fills, gain excluding the best two days, and settlement-impact sensitivity. This is a paper decision. A profitable retrospective window alone does not qualify it for live use. [Sizing replay](../methods/replay_directional_size.py) · [Competition schedule](../../task/README.md#competition-clock-and-caps)
