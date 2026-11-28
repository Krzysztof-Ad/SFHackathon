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
