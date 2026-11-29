# Independent fair-limited morning replication

At 23:52:33.478 UTC on November 28, 2026, register the twelve consecutive unopened rounds for November 14–25, 2025. The first gate opened at 23:53:00 UTC with a 23:53:30 cutoff. Apply the exact previously frozen rule from `0c474d4`.

## Rule and controls

During 06–11 UTC inclusive, require the original V5 untrailed physical spread to exceed €5/MWh. Increase only the native outermost 6 MW buy limit to V5 day-ahead forecast plus the physical spread less €5/MWh. Keep the original limit if it is already higher. Round to the organizer's €0.0001/MWh tick and limit the bid to the brief ceiling and at least one tick below the best native sell. Every other limit and MW remains native. The matched placebo applies the same nonnegative change on the lowest-priority sell, subject to the floor and strict no-cross constraint. Same-volume marketable morning buy and sell control books are also frozen. [Original rule](morning_limit.py)

The observer reads the same-round checksummed V5 forecast and independently frozen native V3 book. On accepted trial days it derives native from the actual pre-submit shadow. It stores the fully assembled candidate, placebo and control quotes before deadline. No organizer API polling is needed beyond the established source observers.

## Book-window amendment

The original collector was started with the thermal data directory unset and missed the standalone November 14 book. That day's native and V5 source proofs were stored before deadline. The rule and parameters had already been registered, so the original November 14–25 analysis deterministically reconstructs November 14 from these source receipts and marks it as reconstructed.

At 23:54:11.330 UTC, before any of the originally registered outcomes completed, extend the standalone book-frozen window by one date to cover November 15–26 inclusive. Keep both windows separate. The first standalone book, November 15, froze at 23:53:46.921 UTC, 13.08 seconds before cutoff, with SHA-256 `1fe919d5507bc7076c21101c510ea770e473ff7460ddf3b089c453148c63d18e`. Record every registered date regardless of capture or signal occurrence.

## Released comparison

Remove all accepted rungs and reinsert the actual book to reconcile official clearing and side fills. Reclear the independently frozen books on the same residual curve and released settlement. Report gross cash and paired edge, charge €5 and €15 for each incremental absolute signed MWh, and repeat after omitting each comparison's best delivery date. For actual peer comparisons, sum candidate and official cash over matched noon-to-noon windows and difference the same named teams' aggregate public score at the identical cutoff. This uses actual named peer returns and fixes the market outcomes across our paper books.

```sh
SFH_THERMAL_DATA="$THERMAL_DATA" uv run python \
  research/methods/thermal_gate/replicate_morning_limit.py "$PAPERS" --seconds 900
SFH_THERMAL_DATA="$THERMAL_DATA" uv run python \
  research/methods/thermal_gate/replicate_morning_limit.py "$PAPERS" --grade --board "$BOARD"
```

[Reproducible observer and scorer](replicate_morning_limit.py) · [First forward window](directional_rung.md)

## Results

The amended window contains all 12 eligible delivery days with fully assembled paper books before deadline. All 288 products matched released curves and the official book. The registration and amendment digests are `ee25ab0932a2e4569a08cf2f013a5e46b2acdaf2106c76da842659bc2b0a28ea` and `15ca9bb4e51faae794ec72e57b613c2c8ced941668e64755d41c4a011a465f43`. The final independent November 26 book froze at 23:59:14.630 UTC, 15.37 seconds before its cutoff.

| Window | Policy | Gross EUR | Edge EUR | Drop best EUR | €5/MWh edge EUR | €5/MWh drop best EUR | €15/MWh edge EUR | €15/MWh drop best EUR |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Nov 15–26 full book freezes | Native | 67,265.24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Nov 15–26 full book freezes | Fair-limited buy | 72,199.02 | +4,933.78 | +2,189.65 | +3,643.78 | +1,079.65 | +1,063.78 | −1,140.35 |
| Nov 15–26 full book freezes | Reverse placebo | 64,993.54 | −2,271.69 | −2,901.42 | −2,901.69 | −3,441.42 | −4,161.69 | −4,521.42 |
| Nov 15–26 full book freezes | Marketable morning buy | 74,729.41 | +7,464.17 | +4,616.87 | +5,334.17 | +2,666.87 | +1,074.17 | −1,233.13 |
| Nov 14–25 with Nov 14 input reconstruction | Native | 75,361.68 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Nov 14–25 with Nov 14 input reconstruction | Fair-limited buy | 82,297.77 | +6,936.09 | +4,191.96 | +5,616.09 | +3,051.96 | +2,976.09 | +771.96 |
| Nov 14–25 with Nov 14 input reconstruction | Reverse placebo | 73,048.96 | −2,312.72 | −2,942.44 | −2,912.72 | −3,452.44 | −4,112.72 | −4,472.44 |

The fair rule changed one native quote in 53 products and changed net fills in 43. It preserved the full original book on November 16 and 19. On November 22 it moved four quotes and both fills and cash were unchanged. Across the twelve book-frozen days it beat native on six, trailed on three and tied on three. Both ledgers recorded the same worst day cash of −€11,800.19. The fair rule changed 258 absolute signed MWh and the marketable comparison changed 426. November 14 had no standalone candidate freeze. Its independently stored V5 and native inputs were frozen at 23:53:16.960 and 23:53:17.273 UTC. That reconstructed date adds €2,211.37, so report both windows separately.

| Matched noon-to-noon releases | Native and actual team rounded EUR | Fair-limited EUR | Reverse EUR | aLLMighty aLLMonds EUR | gex EUR | Els Quantre Fantàstics EUR |
|---|---:|---:|---:|---:|---:|---:|
| 11 within November 15–26 | 65,352.98 | 70,029.06 | 62,924.58 | 27,445.62 | 144,754.62 | 75,161.26 |
| 11 within November 14–25 | 50,630.18 | 55,354.90 | 48,317.46 | −33,382.68 | 106,066.44 | 18,397.29 |

Each public window matched the team's actual result within €1. The fair-limited book improved our paper return by €4,676.08 across the amended peer intervals. The peers' aggregate scores are observed. Rival quotes and settlement remain fixed for the counterfactual. The SHA-256 digests of the original and amended hourly results are `845f08daabc7e3bb3fa0c9e28687fd37333bc44368bb719a6f240479ddda9289` and `0ccede5d0d04ddd26cf7cc387f91ad1ce234a312c0040b126af4ebafc7b66676`.

## Separately submitted December 5 book

The one-book trial ran release `4f2b597` for December 5 delivery. The original V3 and candidate books were sealed at 00:03:44.425139 UTC on November 29, 2026. Revision 1 was accepted at 00:03:44.556251, ahead of the 00:04:00 deadline. All 480 accepted rows exactly matched the original fair-limited rule applied to the pinned V3 shadow and same-round forecast. Only the six outer 6 MW buys at 06–11 UTC changed. The watchdog restored V3 at 00:03:45. The next regular December 6 book was accepted at 00:04:05.589485 with all 480 native orders and the usual 6 MW rungs.

On released curves, December 5 earned **−€14,795.13** on 540 MWh versus **−€14,223.86** on 504 MWh for the same-size V3 counterfactual. The paired difference was **−€571.27**. All six changed hours added 6 MW of buy fills. Their respective cash differences from 06 through 11 UTC were +€186.62, +€46.02, +€61.53, −€280.40, −€306.94 and −€278.11. The 36 incremental signed MWh imply **−€751.27** with a €5/MWh charge and **−€1,111.27** with a €15/MWh charge.

Both equal-price queue intervals collapsed. Removing and reinserting every actual order reproduced official fills with zero MW discrepancy and cleared prices within €0.000050/MWh of the unrounded publication. The counterfactual uses the same released settlement and the same rival book. Final grading completed at 00:05:07.125 UTC. The trial audit SHA-256 is `4149f4d5ca7d82ea316a538d1278d60d87008b99feb9a79d25aebe14639c974d`. The hourly grade SHA-256 is `6637eda1cc04038ef3308871befddbdddd877566ceefd48b58fb952e964773a4`. [Trial release](https://github.com/Krzysztof-Ad/SFHackathon/commit/4f2b597) · [Clearing and queue validation](https://github.com/Krzysztof-Ad/SFHackathon/blob/e3bdc2b/research/methods/score_wider_phase.py)
