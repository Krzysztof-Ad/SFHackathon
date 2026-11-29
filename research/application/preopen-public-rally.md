# Pre-open public rally and half-sized sells

The research question is whether the last broad leaderboard rally predicts the next delivery day well enough to change V3's directional exposure. On a qualifying rally, use the ten native sell limits at 3 MW each and keep the ten 6 MW native buys. The active 60 MW brief applies. The inverse placebo halves sells only when a complete admissible scoreboard pair is observed and fails the rally rule. With no complete pair, both policies keep V3. The independent gate comparator halves sells when the mean freeze-time direct spread (`sp4`) is greater than €1/MWh.

A qualifying rally means at least 14 of the 20 other teams earned strictly positive cash and their median change exceeded €5,000 in a complete one-day simulated-noon scoreboard interval. Match all 20 by team ID. The team's own cash never enters the threshold. Preserve prices and every opposite-side order. Every actual accepted 480-row book is removed and reinserted, and the proposed books use the same residual curves and observed settlement. The €5 stress charges each incremental absolute signed MWh relative to native.

## Availability

At 00:07:51.238 UTC on November 29, 2026, register the next 12 simulated delivery dates, December 14–25, 2025. The first scheduled opening was at 00:08:00 UTC. Some early observer records seal the native reference and board inputs before cutoff, with the derived price-and-volume book reconstructed from those inputs. Later records also seal the derived book.

Require a one-day same-game scoreboard pair whose two observations precede the actual opening to use the D−1 noon cutoff. The existing board collector appends full named board responses and the paired game status. Actual `opened_at` and submission deadline must match the same gate's round. If unavailable, the scheduled opening is a conservative lower bound. If there is no pre-open evidence for the D−1 pair, fall back to cutoff D−2 noon or earlier, with independently recorded observations before the paper deadline. This fallback relies on age of the release and is tracked separately from an actual pre-open observation. The date-only D−1 replay deliberately ignores wall-clock availability and diagnoses the risk of assuming a recent release was forecast input.

For example, December 15 was scheduled to start at 00:08:30, actually opened at 00:08:34.791, and the observed December 14 noon board was stamped 00:08:39.486. A same-round status and still-open deadline authenticate the read. They establish activity after opening for that observation. The prospective paper's reliable last signal was December 13 noon.

## Initial historical grades

The named board starts on September 28, allowing October 1 as the first fully matched two-day-lag delivery. November 28 is missing the native source seal. Other dates have a proven native reference, accepted results and released curves. Every chosen rally date in both windows used D−2 and agreed with the conservative policy. Historical file timestamps may correspond to repeated reads of the same cutoff. This can make the exact-open evidence less complete, so the analysis avoids assuming earlier accessibility.

| Chronological window | V3 overlay | Active days | Gross edge EUR | Edge excluding best two EUR | €5/MWh stressed edge EUR |
|---|---|---:|---:|---:|---:|
| Oct 1–Nov 15, 46 dates | Rally | 14 | +5,449.26 | −3,252.17 | +51.61 |
| Oct 1–Nov 15, 46 dates | Inverse | 32 | −18,990.63 | −37,225.16 | −34,822.53 |
| Oct 1–Nov 15, 46 dates | Mean direct spread > €1 | 29 | −3,099.03 | −21,333.57 | −12,380.77 |
| Oct 1–Nov 15, 46 dates | Unverified D−1 | 14 | −3,307.89 | −8,359.85 | −8,054.41 |
| Nov 16–Dec 13, 27 dates | Rally | 7 | +6,798.05 | −2,019.18 | +3,833.86 |
| Nov 16–Dec 13, 27 dates | Inverse | 20 | +10,501.23 | −3,744.54 | +2,983.93 |
| Nov 16–Dec 13, 27 dates | Mean direct spread > €1 | 22 | +10,931.30 | −3,314.47 | +2,684.82 |
| Nov 16–Dec 13, 27 dates | Unverified D−1 | 8 | +4,324.70 | −704.72 | +1,533.88 |

Using D−1 based only on simulated cutoff changed the signal on 20 of 46 early dates and seven of 27 later dates. The next delivery's mean clearing-to-settlement spread in the early window was −€0.50/MWh after a rally versus +€3.14 otherwise. It was +€7.77 versus +€13.94 in the later window. The aggregate public return reflects different hours and portfolios, and the lag changes which delivery window it describes. The mild gross sell-veto gains in both windows lose their advantage after excluding two dates.

## Reproduce

The registered paper directory contains `registration.json`, early local input seals and later full book records. Use the append-only board-and-status log as well as the named daily board snapshots. The script uses the read-only writer ledger by default.

```sh
uv run python research/methods/paper_public_rally.py \
  --papers "$PAPERS" --centers "$CENTERS" --curves "$CURVES" --board "$BOARD" \
  --output "$REGISTERED"
```

Add `--watch 700` to capture on future gates registered in the same local manifest. [Observer and scorer](../methods/paper_public_rally.py) · [Official auction reclearing](first-wider-phase-grading.md)

## Prospective December 14–25

All twelve registered gates had immutable predeadline input evidence. December 14–18 use those sealed inputs, and December 19–25 also have the complete quote and size decisions frozen before deadline. All twelve signals used D−2. Ten selected pairs were directly observed before the elected opening bound, and two used the conservative age rule. The nine paired observations of a D−1 board during its next open round came 1.24–24.70 seconds after the actual opening.

| Overlay | Active days | Gross edge EUR | Edge excluding best two EUR | €5/MWh stressed edge EUR |
|---|---:|---:|---:|---:|
| Rally | 5 | −5,851.55 | −6,546.25 | −6,895.29 |
| Inverse rally | 7 | −14,933.06 | −15,435.93 | −17,068.03 |
| Mean direct spread > €1 | 8 | −5,015.73 | −5,710.43 | −5,839.44 |
| Unverified D−1 | 6 | −8,720.33 | −9,415.03 | −10,604.07 |

Native earned €47,622.59 and the rally book earned €41,771.04. The seven fully frozen books alone lost €2,133.31 relative to native. All alternative book queue cash bounds collapsed. The next day's mean published settlement-minus-clearing spread averaged +€0.45/MWh after a rally and −€5.54 otherwise. The five rally books still delivered only one winning cash change. The cash evidence does not support automatically changing native exposure based on this scoreboard threshold.

The prospective registration digest is `74f1cf015994c53c12e3fd42a707941e5679f31f06ca49e2dab1d05896a402c9`, the combined grades digest is `bb3df98feca0d58b89ad4625b919e5937c2888baa9e94f6ea8717f80ca9c45fd`, and the timing diagnostics digest is `4ac85acfa024ce8cc0b034ce7a1d9dce091e9b4db79633533e3aced4c1008c99`.
