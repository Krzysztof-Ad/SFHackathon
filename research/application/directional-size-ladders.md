# Directional size on native V3 ladders

The rule uses the sign of the mean settlement-minus-clearing spread over the previous 24 released hours and the sign of each product’s gate-only direct spread forecast `sp4`. `sp4` is the untrailed forecast archived by the thermal collector. When both signs agree, buy support keeps the full native buy cap and halves the sell cap. Sell support does the reverse. Conflicts, zero signals and missing inputs retain both native side caps. Every V3 price, native rung and delivery product stays the same. For example, at 60 MW the confirmed side has ten 6 MW orders and the opposing side has ten 3 MW orders. [Replay and rule](../methods/replay_v3_directional_size.py) · [Gate timing](../../task/data-and-timing.md)

The neutral comparison offers 75% on both sides on those same confirmed hours. Its submitted total matches the directional book hour by hour. A separate benchmark scales the full V3 cash series by the ratio of directional to V3 filled MWh within each complete cohort and stress. This matches executed turnover with an after-settlement arithmetic comparison. It uses the native book’s realized P&L per MWh.

## Matched wider-cap replay

The samples are the same 15 May and 23 June predeadline forecast days as the [daylight midpoint study](daylight-midpoint-ladders.md). May agreed on 42 buy and 171 sell hours out of 360. June agreed on 95 buy and 198 sell hours out of 552. Each candidate is inserted independently after removing the actual 20 MW book. The rival sensitivity increases exact interior 20 MW steps to the tested cap at the same price. Exact reclearing determines the cash and filled MWh of each offered book. [Curve replay](../methods/paper_v3_allocation_curves.py)

| Cohort | Cap | Full V3 gross EUR | Directional gross EUR | Neutral gross EUR | Equal-filled native EUR | Full / directional worst EUR | Full / directional loss days |
|---|---:|---:|---:|---:|---:|---:|---:|
| May | 60 | 252,382.29 | 253,548.97 | 201,802.50 | 247,602.87 | −34,491 / −35,395 | 3 / 3 |
| May | 180 | 594,839.91 | 600,765.19 | 482,600.92 | 576,863.63 | −71,962 / −75,338 | 3 / 2 |
| June | 60 | 64,198.22 | 97,616.50 | 75,264.14 | 57,139.00 | −30,763 / −30,504 | 12 / 11 |
| June | 180 | 4,061.91 | 121,581.41 | 62,524.23 | 3,479.74 | −89,886 / −87,934 | 13 / 12 |

These are scaled-rival results with fixed settlement. Directional June filled 11,877 MWh at 60 MW and 31,981 MWh at 180 MW, down from full V3’s 13,345 and 37,332. After excluding its two best paired gain days, directional retains €6,962 and €31,806 of June lift at 60 and 180 MW. May retains −€428 and +€434. June directional drawdown improved from €62,158 to €53,639 at 60 MW and from €189,113 to €163,594 at 180 MW. The neutral book had a smaller gross worst-day loss at both caps, with lower full-window cash.

## Settlement and entry sensitivity

For the feedback stress, shift settlement by `−β × (replayed signed MW − official signed MW)` and multiply by replayed signed MW. The two β values are €0.0187 and €0.0374/MWh per MW. They are sensitivities to our hypothetical fill change. Rival repricing and settlement responses remain unobserved at the later caps. The variant below also reclears with all quotes €5 farther from the center and charges €5 per filled MWh. The trader never uses either settlement stress or the inferred rival steps to construct orders. [Market design](../../task/sf-hackathon-competition-0.4.9/02_game-description.md#the-market)

| Cohort | Cap | Full V3 EUR | Directional EUR | Neutral EUR | Equal-filled native EUR | Full / directional worst EUR |
|---|---:|---:|---:|---:|---:|---:|
| May | 60 | 163,245.70 | 163,512.12 | 133,032.84 | 161,674.56 | −34,191 / −34,191 |
| May | 180 | 323,411.74 | 326,304.98 | 273,618.92 | 315,963.44 | −59,045 / −61,697 |
| June | 60 | 4,423.81 | 34,766.85 | 20,833.88 | 3,955.23 | −27,089 / −27,089 |
| June | 180 | −151,836.44 | −37,486.21 | −79,597.73 | −130,302.86 | −94,077 / −73,336 |

With scaled rivals, €5 entry stress and β = €0.0374/MWh per MW, directional June still loses money at 180 MW despite its larger relative improvement. Adverse settlement and competitors’ responses are particularly relevant at this cap. The two frozen samples use 20 MW phase inputs and outcomes. They offer evidence about the size rule under the described counterfactuals.

## Reproduce and capture

Use the same `CENTERS`, `CURVES` and `LEDGER` as the daylight replay. The script prints both rival scenarios, both entry stresses, both feedback coefficients and a fixed-settlement result for each. The existing wider-phase observer records directional and neutral size books with their per-hour confirmation side and the exact full V3 shadow when the gate receipt is available. Its SDK calls read status. [Observer](../methods/paper_v3_physical_ladders.py)

```sh
uv run --locked python research/methods/replay_v3_directional_size.py \
  --ledger "$LEDGER" --centers "$CENTERS" --curves "$CURVES"/curves*.parquet
```

[[v3-auction-allocation]] · [[daylight-midpoint-ladders]]
