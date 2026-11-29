# Should V3 use more of the cap on a strong spread forecast?

Keep pinned V3 as the live baseline. Moving the outer four rungs inward achieved the desired exposure on recent auctions. It also amplified the position we most wanted to avoid on rising-premium days. Moving the whole center earned more overall, but nearly all its incremental gross profit came from two days. The evidence supports keeping that version on paper.

## How reliable is a strong forecast?

A “high” day here has mean hourly settlement minus day-ahead clearing above €10/MWh. A high absolute electricity price alone does not pay a long position. For each hourly call, the signed edge below is the forecast direction times the realised spread at the original clearing price. It is a gross return for an assumed 1 MWh fill. An additional executable bid faces a different fill probability and can change clearing.

| Sample, forecast magnitude above €15/MWh | Qualifying hours | Correct direction | Mean signed edge |
|---|---:|---:|---:|
| 2024 archive, pinned timing, two fits | 2,889 | 57.6% | +€10.36/MWh |
| 35 matched Oct–Jan dates, buys only | 100 | 75.0% | +€29.12/MWh |
| Same dates, sells only | 109 | 53.2% | +€16.75/MWh |
| 39 matched March 1–April 14 dates, both sides | 409 | 53.5% | +€1.63/MWh |

On those latest 39 dates, 403 of the 409 signals were sells. At the lower €12 threshold there were 488 calls, 53.5% correct for +€1.17/MWh. Native V3 was already on the predicted side in 399 of 409 strong hours and held 36.7 MW in the predicted direction on average, or 61% of the 60 MW cap. It was fully positioned in 34 hours. A single additional aggressive 6 MW rung earned €3,848 over native before settlement feedback, or €1.73 per additional filled MWh. The €5 sensitivity and modeled feedback took that to −€8,958. Hours share market conditions within a day. The uncertainty is greater than 409 independent bets would imply. [Matched native signal audit](https://github.com/Krzysztof-Ad/SFHackathon/blob/f34e01ba2a50ae9883a71cd35fb87f457219a082/research/methods/thermal_gate/large_spread_calls.md) · [Archive, earlier rivals and day-cluster uncertainty intervals](https://github.com/Krzysztof-Ad/SFHackathon/blob/d7efcbb66b1a90583a54731b7935010da2a4f135/research/methods/physical_midpoint/strong_signal/README.md)

## What changed in the actual 60 MW auction?

The primary shift in EUR/MWh was sign(S) × min(20, 10 × (max(|S| − 15, 0) / 10)^1.35). For a positive forecast of €20, €25 or €30/MWh the center moves €3.92, €10 or €17.29 respectively. The rule leaves weaker hours alone. The inner and outer alternatives allocate 24 MW to four rungs, using 10, 7.333, 4.667 and 2 MW, and preserve the 60 MW side cap. The outer version relocates those rungs near the inside price. Fixed €10/€20 shifts of the favored four rungs and whole-center shifts are distinct experiments.

Each of the following 936 hourly books comes from one of 39 dates where both forecast components were reconstructed and their sum matched all 24 native accepted centers within €0.000051/MWh. Six dates failed that check. We removed the team's observed orders and re-cleared each alternative against the released rival curve. Re-inserting the native book reproduced clearing and side fills. Rivals' bids are fixed. The feedback sensitivity moves settlement against a change in position by €0.01843/MWh per net MW. The additional €5 charge per changed net MWh is a stress assumption. The competition ranks actual cumulative profit.

| Change from V3 | Gross Δ | Δ with feedback and €5 stress | Δ on 16 high days, gross | Strong hours at ≥48 MW / at 60 MW in forecast direction |
|---|---:|---:|---:|---:|
| Native V3 | €0 | €0 | €0 | 27% / 8% |
| Move and front-load the inner 24 MW | −€214 | −€1,730 | −€5,671 | 27% / 8% |
| Relocate and front-load the outer 24 MW | −€697 | −€43,836 | −€108,280 | 89% / 60% |
| Shift the entire center, keep equal rungs | +€31,053 | +€14,681 | −€30,924 | 50% / 30% |

The whole-center gain fell to €737 gross after removing its two best days. Removing the two best days by stressed return yielded −€13,712 after feedback and stress. It gained €65,065 gross on the 16 days with mean spread below −€10. Changing just the inner four prices by a fixed €10 or €20 yielded +€2,334 or +€2,071 gross, falling to −€154 or −€585 with feedback and stress. [Policy results](exact-period.summary.csv) · [Daily results](exact-period.daily.csv) · [Hourly fills](exact-period.parquet)

On the earlier 35 rival dates, the nonlinear whole-center shift made €37,320 over native after modeled feedback. A linear shift made €40,530. A fixed €20 whole-center move got to 80% of cap in 88% of strong hours but added €49,185 of losses on adverse hours. Changing the exponent through 1.2–1.5, the tranche through 30–50%, or pulling the opposite side back €10–20 did not establish one generally preferable shape. Simulating 180 MW against the 2024 archive, the nonlinear rule gained €128,224 at nominal feedback and lost €127,938 when feedback doubled. Actual rival orders from the 180 MW phase were outside these comparisons. [Full parameter and cap comparison](https://github.com/Krzysztof-Ad/SFHackathon/blob/d7efcbb66b1a90583a54731b7935010da2a4f135/research/methods/physical_midpoint/strong_signal/README.md)

## Does confirmation from the previous day help?

The teammate's 549-day archive study reported +€1.19m for V3 at 60 MW after modeled feedback when the already-released mean spread and the hourly signal pointed the same way. We independently implemented the described rule on the 39 matched field dates. All dates had 24 completed hours with both market prices in the archived gate snapshot. We clipped those hourly spreads at ±€140 before averaging and required absolute mean above €8, absolute forecast above €5 and matching signs. On the favored side the ten offsets ranged from €1.5 to €15.5 with weights decreasing from 1.8 to 0.4. The opposite side moved €8 farther out. This is a replication from the note's specification.

The rule activated in 362 hours, including just seven buys. It lost €23,897 gross, €31,272 after modeled feedback, and €71,346 with feedback and €5 stress. On high-premium days it gave up €115,361 gross versus V3. It added €113,164 on negative-premium days. This market-specific reversal is material to promotion. [Teammate's archive study](../../application/convex-hossa-destabilization.md) · [Hourly confirmation replay](confirmation.csv)

## Prospective check and reproduction

The six April 26–May 1 delivery gates were registered in advance. Five reconstructions failed native price parity and were excluded before grading. On May 1 the corrected gate observer matched all 24 native centers within €0.00005 before close. Two strong calls, both sells, were correct. Only one nonlinear limit change increased the position, from 36 to 42 MW short. The rule earned €406 gross over native, or €372 after feedback and €5 stress. Fixed whole-center moves of €10 and €20 earned €1,417 and €3,136 gross. One verified day supplies no prospective evidence of upside capture on strong buy calls. [Registration](protocol.md) · [Six-gate coverage](gate-coverage.csv) · [Verified receipt](gate-2026-05-01.json) · [Forward hourly comparison](forward.csv)

The March–April input [component forecasts](verified-components.parquet) and [auction identifiers and hashes](exact-period.sources.csv) are included together with the [excluded dates](exact-period.gaps.json). Use the linked nonlinear study's `score.py` with those forecasts and the released curves, then `summarize.py` on its output. The local `confirmation.py` reads the same matched hours plus gate snapshots. The local `capture.py` uses the premium25 study's `components.py`; `grade.py` accepts the directory containing `score_wider_phase.py`. Input paths are CLI arguments. The observer reads the ledger in read-only mode. [Nonlinear book implementation](https://github.com/Krzysztof-Ad/SFHackathon/tree/2b8ac51d6f7258a5b1acae87744042cddc6b1c9d/research/methods/nonlinear-v3) · [Gate recovery](https://github.com/Krzysztof-Ad/SFHackathon/blob/d7efcbb66b1a90583a54731b7935010da2a4f135/research/methods/physical_midpoint/premium25/components.py) · [Auction replay engine](https://github.com/Krzysztof-Ad/SFHackathon/blob/e3bdc2b9aaa926dae0fe32c0db78b07c574ed484/research/methods/score_wider_phase.py)
