# A tighter V3 ladder, midday sell pull-back and a physical tilt

**Live since 01:47 UTC on 29 November 2026** (first book: delivery day 2026-07-01, 60 MW). The writer runs release `c96eee0` from branch `live/v3-highs`. It is pinned V3 plus an optional ladder profile, `~/.local/state/sfhackathon/live/ladder.json`, read at every round. With no profile the book is byte-identical to `f0b3bba`. [Writer change](https://github.com/Krzysztof-Ad/SFHackathon/tree/live/v3-highs) · [Profile generator](../methods/live-highs/make_profile.py)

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

## Caveats

- Ladder constants were chosen in-sample from a neighbourhood that is positive in every quarter at 60 MW. The third quarter (December–February) is the weakest for every variant and is slightly negative at 180 MW with the tilt.
- No 180 MW rival book has been observed. Re-grade after the first settled 180 MW rounds with `shadow.py`.
- The worst replayed day for the live rule is −€86k at 60 MW and −€247k on the 180 MW proxy.

## Operating it

- Change settings without a restart: `uv run python research/methods/live-highs/make_profile.py ~/.local/state/sfhackathon/live/ladder.json --k 0.5 --clip 10 --install`.
- Return to the native V3 book at the next round: delete `~/.local/state/sfhackathon/live/ladder.json`.
- Return to the pinned release: `python3 src/deploy_live.py f0b3bba`.
- Compare accepted books with the native ladder on released curves: `cd research/methods/live-highs && uv run python shadow.py 2026-07-01`.
