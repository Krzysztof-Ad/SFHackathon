# Bounded V3 calibration trial

The baseline and default fallback is pinned V3 `f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff`. The candidate uses its unchanged strategy, live model inputs, and order validation. Save the original same-size V3 limits before the PUT and shift both sides by half the prior seven days’ median settlement-minus-original-midpoint error, capped at ±€15/MWh. Each hour must finish by the simulated gate.

The operator runs at most three one-MW books in five minutes. Restore the original writer on an aggregate €250 released loss, €150 of released underperformance against the strict-fill shadow before another book, a health failure, or the end of the trial. After settlement, remove the candidate from the released curves, insert the saved V3 shadow, and compare both against the same realised prices.
