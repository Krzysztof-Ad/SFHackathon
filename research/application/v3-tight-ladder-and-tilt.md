# A tighter V3 ladder, midday sell pull-back and a physical tilt

**Live since 01:47 UTC on 29 November 2026** (first book: delivery day 2026-07-01, 60 MW). The writer runs release `c96eee0` from branch `live/v3-highs`. It is pinned V3 plus an optional ladder profile, `~/.local/state/sfhackathon/live/ladder.json`, read at every round. With no profile the book is byte-identical to `f0b3bba`. [Writer change](https://github.com/Krzysztof-Ad/SFHackathon/tree/c96eee0694fdcb4020a0d3da7c045e153d58dd22) · [Profile generator](../methods/live-highs/make_profile.py)

## Why V3 loses on high-spread days

Across 298 native 60 MW days (2025-07-31 to 2026-05-25), V3 earned €1.19m. It made €1.07m on the 65 days whose mean spread was below −€30/MWh and lost €160k on the 68 days above +€30, where its mean net position was short. In hindsight the hourly spread is about 93% explained by the realised residual-load forecast error (slope ≈ €0.0184/MWh per MW), so a high day is a physical surprise. Daily mean spread has a lag-1 autocorrelation of 0.08. Since March 2026 clearing has sat about €12 above V3's center and the book has been persistently 20 MW short. [Hourly ledger table](../methods/live-highs/ledger_hours.py)

## Evidence

Every figure below re-clears the alternative book against rivals' released orders with our accepted rungs removed. Reinserting the accepted book reproduces official clearing and fills on 7,009 hours. Rivals' orders are fixed. Settlement moves €0.01843/MWh against each MW of changed net position. The 180 MW column triples our MW against the 60 MW-era rival books, so it is a proxy. [Harness](../methods/live-highs/harness.py) · [Combination study](../methods/live-highs/combo.py)

| Book, change versus native V3 | 60 MW Δ | Paired daily t | Days > +€30 | 180 MW proxy Δ | 180 MW at 2× feedback |
|---|---:|---:|---:|---:|---:|
| Span 14 instead of 30.5 | +€379k | 2.59 | −€85k | +€582k | +€103k |
| Span 14, midday sells on outer rungs | +€449k | 4.00 | +€303k | +€884k | +€490k |
| Same plus tilt k = 0.5, clip €10 (live) | +€656k | 4.16 | +€394k | +€1,365k | +€793k |
| Same plus tilt k = 1 | +€904k | 3.44 | +€545k | +€1,741k | +€764k |

The live rule, for both the 60 and 180 MW caps:

- Center = V3 fair + 0.5 × clip(Ŝ, ±10). Ŝ is a ridge forecast of settlement minus clearing from gate forecasts only: each forecaster's deviation from the auction's forecast mix, wind and solar level, residual load over announced thermal capacity, and hour dummies. Its walk-forward correlation with the spread is 0.12. [Predictor](../methods/live-highs/physical_tilt.py) · [Deployed coefficients](../methods/live-highs/s_hat_coef.csv)
- Ten equal rungs per side at 4.5 + 14 × linspace(0, 1, 10)^1.35 from the center at 60 MW. The 180 MW entry uses span 18: on 349 days of the 180 MW proxy it earned €1.51m over native at the estimated feedback against €1.60m for span 14, and €1.06m against €0.95m at twice the feedback. Front- or back-loaded rung weights changed either figure by less than 10%. [Weight and span check](../methods/live-highs/weights180.py)
- For delivery hours 10–15 UTC, all sell MW sits on five rungs €18.31–35 above the center. Inner sells there faced a mean spread near +€8 in both halves of the sample.

Independent reviewers reproduced the ladder and midday results and found no gate leakage. The tilt alone is weaker (t = 1.87 at 60 MW, most of its gain in the first half), which is why it runs at half strength with a clip. Shifting the center toward recent clearing, following or fading rival pressure, and walk-forward conditional tables added nothing after verification. [Reviewer scripts](../methods/live-highs/)

## Stronger tilt with a blended forecast (live since 02:11 UTC)

The leaders earned €400–630k over simulated May 25 to July 24 while we earned €170k. The first profile used only a small part of the forecast: the sign of Ŝ alone is worth about €5/MWh on a filled MWh. Three changes followed, all graded on 349 days including 52 the first study never saw. [Strength and directional tests](../methods/live-highs/directional.py) · [k, clip and span grid](../methods/live-highs/k2_grid.py) · [Blend test](../methods/live-highs/blend.py)

| Setting, change versus native V3 | 60 MW Δ | t | 180 MW proxy Δ | t | 180 MW at 2× feedback |
|---|---:|---:|---:|---:|---:|
| First profile: hourly Ŝ, k 0.5, clip 10 | +€758k | 4.6 | +€1,598k | 3.3 | +€945k |
| Hourly Ŝ, k 1, clip 20 | +€1,065k | 4.0 | +€1,972k | 2.7 | +€1,105k |
| Blend, k 1, clip 20 | +€1,376k | 4.3 | +€2,852k | 3.2 | +€1,845k |
| Blend, k 1.5, clip 30 (live at 60 MW) | +€1,573k | 3.8 | n/a | | |

The blend is Ŝ = hourly forecast + 0.5 × (day-level forecast − the hourly forecast's day mean). The day-level model is a ridge on daily and three-block means of the same gate features plus weekday. An independent reviewer found no look-ahead in it. Used alone it beats the hourly model only in the first half of the sample (paired t = 1.3), which is why it enters at half weight: the blend improves every quarter of the hourly model at 60 MW. The 180 MW entry uses k = 1, clip 20 and span 18. Pure directional books (the whole cap on the forecast side) lose at 180 MW because our own position moves settlement by €3.3/MWh at full size. A day-level model with thermal, calendar or trailing-error features did not beat the blend. [Day-level model](../methods/live-highs/pred2_search.py) · [Deployed day coefficients](../methods/live-highs/day_coef.json) · [Reviewer script](../methods/live-highs/v2_skeptic.py)

The first promotion attempt of the release that supports the blend timed out under CPU load from research jobs and rolled back automatically. The rounds at 02:06:05 and 02:06:35 UTC went without a book. Research scripts now run through `run.sh` on one low-priority thread.

## Fifty small ideas and three forecast upgrades (02:15–02:36 UTC)

Five Opus agents each proposed ten changes (rung geometry, forecast shaping, center corrections from yesterday's auction, regimes and sizing, auction mechanics). Fifty Haiku agents coded and graded one idea each against the live rule with `quick.py`, and Opus reviewers re-implemented the three that passed the screen. Forty-seven ideas were flat or negative, including volatility- or disagreement-scaled spans, winter tilt damping, deadzones and power transforms of the forecast, marketable blocks, rival-pressure spans and feedback-capped sizing. [Tester](../methods/live-highs/quick.py) · [Idea scripts](../methods/live-highs/)

| Idea | 60 MW Δ vs live | 180 MW proxy Δ vs live | Reviewer |
|---|---:|---:|---|
| Pull each hour's center toward the day's mean V3 fair by b = 0.05–0.10 | +€59k to +€94k (t ≈ 2) | +€191k to +€302k (t ≈ 2.1) | Paper-only: gain sits in the first half; newest 50 days flat at b = 0.05 |
| Lean with yesterday's net position (center ± €4 when we were more than 30% filled) | +€38k (t = 1.2) | +€167k (t = 1.6) | Paper-only: first half negative |
| Scale the tilt by renewable forecaster disagreement | +€30k (t = 0.6) | +€159k (t = 1.5) | Paper-only: did not reproduce at 60 MW |

The first is live at b = 0.075 with a €10 clip (release `3a0a67e`, profile field `shape_b`). The second was re-tested with the live rule's own simulated position instead of the native book's: leaning every center by c × (yesterday's mean net MW / cap) gained €77k and €212k at c = 2 (t = 2.2 and 2.3), €190k and €473k at c = 6, with both halves, the newest days and the double-feedback case positive at every c. It is live at c = 5 since 02:42 UTC (release `194d353`, profile field `net_lean_c`). The writer reads yesterday's net fills from the round-data feed while bidding, waits at most 1.5 s and skips the lean if the read fails. Two reviewers found no way for the new read to delay or drop a book. With a two-day lag the effect vanishes. [Lean test](../methods/live-highs/netlag_test.py)

Three attempts to improve the hourly forecast itself did not clear the bar. Pooling the 2023–2024 archive lost €16k to €374k (the zero-team market maps forecaster disagreement to the spread differently). Day means of forecast revisions gained €77k and €205k at one ridge strength (t = 1.0) and failed at its neighbours. Hour-block interactions of solar level, wind level, utilisation and disagreement gained €28k and €73k (t = 0.7). [Archive pooling](../methods/live-highs/a4_pool.py) · [Revisions](../methods/live-highs/r4_rev.py) · [Feature tests](../methods/live-highs/c4_features.py)

The non-physical part of the spread (spread minus the fitted effect of realised residual-load and thermal errors, a proxy for the teams' aggregate position) has a standard deviation of €15 in the 20 MW phase and €19–21 at 60 MW. Its autocorrelation is 0.6 at one hour and at most 0.13 at 24 hours, so yesterday's value is no usable signal. [Residual persistence](../methods/live-highs/crowd_resid.py)

## Checks on days the study never saw

The study data ended on 2026-05-25. On the following 37 delivery days (May 26 to July 1, all native books) the same rule earned €84k more than native at 60 MW and €184k more on the 180 MW proxy. Native lost €30k and €115k over those days: clearing averaged €15 above V3's center, the book was short every day, and clearing minus center no longer predicted the spread. The midday sell pull-back carried most of that gain. On the first 11 delivery days traded with the profile (July 1 to 11), the accepted books earned €116k against €91k for the native ladder re-cleared at the same centers. [Recent-period grading](../methods/live-highs/recent.py) · [Profile-era replay](../methods/live-highs/harness2.py)

Shifting the center toward recent clearing or recent settlement (EWMA half-lives of 3 and 10 days, λ of 0.25 to 1) moved profit from low-spread to high-spread days without adding to the total, including over those 37 days, so it stays off.

A day-level forecast built from morning, midday and evening averages of the same features raised the daily out-of-sample correlation from 0.15 to 0.19 and added €153k at 60 MW over the live forecast (t = 1.4). It lost €12k over the last 60 days and needs new writer code, so it stays on paper. A small gradient-boosted model, recency weighting and a two-stage residual-load-error target were all worse than the live ridge. [Predictor search](../methods/live-highs/pred2_search.py)

## What happened at 180 MW

The 180 MW phase began at 03:00 UTC (delivery day 2026-11-23). The book ran at full size with tilt k = 1, clip €20, span 18, shape shrink and lean. Local grading uses each round's official clearing and settlement prices and reproduces actual P&L within €2k; it ignores our own price impact. [Local grader](../methods/live-highs/local180.py)

| Settled 180 MW days | Actual P&L | Native V3 at the same prices |
|---:|---:|---:|
| 10 | −€289k | −€164k |
| 26 | +€12k | −€251k |
| 38 | −€298k | −€430k |
| 53 | −€725k | not rerun |

- Clearing minus V3 fair averaged −€3 (it was +€8 to +€15 for months), and its correlation with the spread turned positive (+0.12 to +0.15, also within days). In the 37 hours where clearing was more than €25 below fair the spread averaged −€62 while the book was 180 MW long.
- The forecast's correlation with the spread was −0.07 hourly and −0.08 by day. Hours with a tilt above +€15 had a mean spread of −€10. In simulated January the raw forecast averaged +26 while realised spreads averaged about −€20 over the last 31 days.
- The fitted relation between the spread and realised errors kept its slope (€0.0179/MWh per MW) and gained an intercept of −€14 in the first 38 days: settlement sat that far below clearing beyond what physics explains, most of all at 09–14 UTC (−€23 to −€32). After day 45 that residual turned positive (+€7), so the hour pattern is not stable enough to trade. [Slope and intercept](../methods/live-highs/resid_fit.py) · [Hour pattern by period](../methods/live-highs/resid_hours2.py)
- Monthly means of the physical part persist (negative March–August, positive September–December in both years), but the non-physical residual moves against them and trailing means of either component do not predict the next day's spread. [Monthly table](../methods/live-highs/monthly_phys.py) · [Level predictor](../methods/live-highs/level_pred.py)

Profile changes during the phase: 03:18 UTC half tilt, 120 MW active, span 12 and a crowd hour profile; 03:21 UTC no tilt, no lean, no hour profile, 36 MW active, span 18. The 180 MW replay proxy (our MW tripled against 60 MW-era rival books) did not anticipate the change in rival behaviour.

## The crowd offsets the forecast at 180 MW

Each spread splits into a physical part (0.0178 × realised residual-load error − 0.0095 × thermal gap) and a residual. The components of the hourly forecast were correlated with both. [Component check](../methods/live-highs/parts180.py)

| Forecast component | 60 MW era: physical / residual / spread | 180 MW era: physical / residual / spread |
|---|---|---|
| Forecaster disagreement | +0.20 / −0.23 / +0.12 | +0.20 / −0.40 / −0.01 |
| Hour-of-day terms | +0.07 / −0.03 / +0.06 | +0.01 / −0.22 / −0.10 |
| Whole forecast | +0.29 / −0.38 / +0.15 | +0.18 / −0.48 / −0.06 |

The forecast still predicts the physical part. The residual now moves against it about one for one: rivals trade the same public signals and their combined position shifts settlement by as much as the signal is worth. A walk-forward model of both parts predicted each (correlation +0.22 with the physical part, +0.47 with the residual) and their sum had no correlation with the spread. [Two-part model](../methods/live-highs/crowd_model.py)

The hour-of-day terms carry no physical information at 180 MW and the crowd still trades them, so fading them works. In a walk-forward test on 59 days the faded hour pattern had a correlation of +0.09 with the spread in both halves and +0.14 within days. Held as a plain position of c MW per EUR of signal with our own settlement feedback charged, it earned €229k at c = 5 (t = 1.75, worst day −€30k) and €370k at c = 10 with a 180 MW limit (t = 1.45, worst day −€60k) over 58 days. The same signal with its sign reversed lost €831k inside a ladder. In 21-day blocks the observed within-day profile kept a positive correlation with the positions (0.76, 0.45, 0.56, 0.95, 0.21). [Walk-forward fade](../methods/live-highs/crowd_fade.py) · [Book and position tests](../methods/live-highs/fade_book.py) · [Drift by block](../methods/live-highs/profile_drift.py)

The live profile holds clip(10 × p, ±150) MW per hour, where p averages the faded hour pattern and the observed within-day spread profile of the 180 MW days (30-day half-life). Each hour gets one marketable rung on the favoured side, €39 through the V3 center, and the rest of the cap is parked €400 away. The first ten settled days earned €79k with fills within 1 MW of target. [Targets and profile](../methods/live-highs/hour_block.py) · [Monitor](../methods/live-highs/hb_monitor.py)

Open risks: the profile is partly fitted on the days it was graded on; the local test ignores our effect on the clearing price; the midday pattern weakened in the latest 13 days as simulated spring approaches; and rivals may refit.

## Caveats

- Ladder constants were chosen in-sample from a neighbourhood that is positive in every quarter at 60 MW. The third quarter (December–February) is the weakest for every variant and is slightly negative at 180 MW with the tilt.
- The 349-day 180 MW figures use 60 MW-era rival books. Actual phase-four comparisons follow below.
- The worst replayed day for the live rule is −€86k at 60 MW and −€247k on the 180 MW proxy.

## Operating it

- Change settings without a restart: `uv run python research/methods/live-highs/make_profile.py ~/.local/state/sfhackathon/live/ladder.json --k 0.5 --clip 10 --install`.
- Return to the native V3 book at the next round: delete `~/.local/state/sfhackathon/live/ladder.json`.
- Return to the pinned release: `python3 src/deploy_live.py f0b3bba`.
- Compare accepted books with the native ladder on released curves: `cd research/methods/live-highs && uv run python shadow.py 2026-07-01`.

## Actual 180 MW rounds

On November 29 at 04:00 Prague time, the first 180 MW book was accepted with 11.5 seconds left. The first five settled books lost €422,845. One almost entirely long book gained €246,155 and the next lost €348,195. A replay at one third of the rung volumes lost an estimated €129,623 on the same 120 hours. The operating desk chose the full 180 MW cap.

These figures come from the team's accepted payloads, official per-order results in its local ledger, and released auction curves. Each comparison removes our accepted rungs, verifies that restoring them reproduces official clearing and fills, and re-clears the alternative while holding rival orders fixed. The assumed settlement move is €0.01843/MWh against each MW of changed net position. Reconcile duplicate price levels using final cumulative supply and first cumulative demand. [Auction harness](../methods/live-highs/harness.py)

| Actual trial | Official cash | Estimated change over the original book |
|---|---:|---:|
| December 20–21, physical tilt multiplier 1.5 at the €20 clip | +€163,958 | +€48,879 for December 21 alone. December 20 would add €5,570 if the writer read the new profile before the first acceptance. |
| December 25–27, all quote levels €5 higher | −€129,339 | +€2,528, or +€384 with twice the assumed feedback. |

The organizer's public graph reports daily team cash. Reconciliation to our ledger matched to cents on all 33 complete comparable books through December 28. A Gaians exposure estimate fitted through December 10 implied roughly 65 MW long from 06 to 17 UTC with little overnight exposure. Prices, identities of limit orders and exact intraday fills are unavailable from team cash. The first 33 eligible books favored moving one 18 MW daytime buy to €0.01 below our center by €23,344. The following 11 eligible books through January 8 favored the incumbent by €40,754 on all 264 hours. At 04:15:28 Prague time the desk began a full-size comparison of the one-rung change. [Official per-team cash](https://hackathon.ana.secfo.dev/screen/data)
