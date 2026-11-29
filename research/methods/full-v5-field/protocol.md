# Full original V5 or pinned native V3, 60 MW

Registered before scoring the selector on 29 November 2026. Primary unit is the 24-hour UTC delivery day. Compare the exact untrailed, tapered V5 quotes against pinned native V3. The target is positive gross daily V5 minus V3 cash. At each delivery D, use three inputs:

- Mean fraction of the other 20 teams with strictly positive daily public cash over three consecutive scoreboard windows ending D−2 noon UTC.
- Fraction positive among aLLMighty aLLMonds, gex and Els Quantre Fantàstics on the last of those noon windows. Those three led the first official snapshot in the archive.
- Mean signed physical settlement-spread forecast for D from original V5's gate-stamped forecast.

Fit standardization and logistic regression (L2, C=0.25, no class weights) on strictly older labeled deliveries through D−3 inclusive. Require 30 matched labeled days. Predict V5 for probability strictly above one half, otherwise V3. Missing required data means V3. No threshold search. The expanding historical test begins when eligible and ends 16 February 2026. Separately report the final historical block, January 17 through February 16, and four future delivery dates, February 28 through March 3. On the four future dates freeze model training through February 16 and use the same live paper capture rule. Inspect realized up/down switches only after grading, and evaluate both complete alternatives on matching dates with a five-euro charge per absolute changed net hourly MWh relative to V3. Settlement holds fixed. All dates are simulated unless explicitly identified as real.

Save a prospective forecast and specified book before the real deadline. Use the existing local source observers and UTC wall time, independently bounded by the organizer's round deadline in the source receipts. No API requests. Hash both candidate books and save selected quotes. Archive missing cases with their reason. Report single-day probability accuracy and Brier score vs a smoothed training-period constant, incremental euros, peak-to-trough drawdown and noon-to-noon aligned leader returns. No live deployment.
