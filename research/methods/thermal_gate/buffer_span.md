# Pinned V3 buffer and span on live 60 MW curves

Evaluate the [lower-buffer proposal](https://github.com/Krzysztof-Ad/SFHackathon/blob/dc40443/ideas.md) with buffers €4.50, €2.50, €2, €1.50 and €1/MWh crossed with passive spans €30.50, €22 and €14/MWh. Power stays 1.35 with ten 6 MW rungs per side. The control uses the sealed original submitted V3 limits. Alternatives recover each native forecast center from its two nearest prices, with precision limited to the submitted tick. Reuse the pinned `f0b3bba` offset and kW split functions. The study checks the installed strategy SHA-256 `8e92a83680d3bc51cdc4798ba8a8adf5a231ba035423aebe1f6ad734c0a45c99`. The round-price exclusion, bound clamping, duplicate rungs and euro tick behavior matched the pinned validator on 120 offline cases including boundaries.

The sample contains 183 dated 60 MW rounds, July 31, 2025 through January 30, 2026. January 24 has no locally evidenced accepted native book or settled own result. January 28 uses the independent native receipt. All other native price arrays matched both independently recovered source paths, including the read-only November 28 ledger fallback. Historical trials use their frozen original native books. The factorial changes no forecast and has no fit. Released curves and outcomes appear only in scoring.

## Metrics

Remove all accepted steps and verify observed clearing, fills and signed cash. Each action is independently re-cleared. The main objective is cumulative EUR after relative settlement-feedback sensitivity `cash − 0.01843 × signedCandidateMW × (signedCandidateMW − signedActualMW)`. The released tape fixes rivals. The model of alternate settlement is an illustrative sensitivity. S5 and S15 subtract the stated EUR charge per gross filled MWh on each book. In this fixed-center grid every alternative changes gross MWh by the same amount as its absolute changed signed MWh. The outputs preserve both calculation paths. The original clearing comparator uses strict limit-priority marks at the published price, with tie fills omitted.

## High-risk cumulative objective

| Buffer / span EUR/MWh | Gross edge EUR | Feedback edge EUR | Feedback edge excluding two best days EUR | S5 edge EUR | S15 edge EUR | Worst gross date EUR |
|---|---:|---:|---:|---:|---:|---:|
| 4.50 / 30.50 native | 0 | 0 | 0 | 0 | 0 | −37,547 |
| 2.50 / 14 | +309,355 | +259,985 | +206,364 | −58,977 | −696,901 | −67,618 |
| 4.50 / 14 | +274,076 | +240,620 | +197,677 | +36,158 | −372,766 | −60,082 |
| 4.50 / 22 | +134,502 | +123,095 | +104,022 | +40,190 | −125,622 | −47,535 |
| 1 / 30.50 | +75,493 | +63,476 | +44,601 | −79,979 | −366,889 | −45,839 |

The 2.50/14 book earned €956,491.40 gross and €907,276.45 after feedback versus native €647,136.57 and €647,291.67. Its gross drawdown was €178,048.64 versus €90,438.20. This is the fixed-sample cumulative leader by either cash measure. Across all cases, increasing a buffer back to €4.50 retained the best S5 alternatives, with €40,189.70 for span €22 and €36,157.83 for span €14.

The monthly feedback winner was 1.50/14 in August, 1/14 in September, native in October, 2.50/14 in November and December, and 4.50/14 in January. January 1–30 matched 29 dates. Native earned €138,648.96 gross. The 4.50/14 leader gained €32,387.74 after feedback and lost €501.68 at S5. The 4.50/22 case gained €17,451.77 after feedback, retained €836.85 after excluding its two best days and kept €4,795.18 at S5. The best low-buffer January case, 2/14, gained €27,032.36 after feedback and lost €29,466.85 after the €5 charge. Its feedback edge after removing the best two dates was −€18,940.35.

## Fixed public cutoffs

Replace our observed cash on each complete matched noon-to-noon window by a hypothetical book. Keep actual team results on the two January windows that overlap the missing January 24 evidence. Match official named field ranks at the same ending cutoff. Every matched window reconciles our actual ledger cash to the observed public score within €3.

| Cutoff | Complete matched changes | Actual rank | Best feedback rank and setting | Gap to fifth EUR |
|---|---:|---:|---|---:|
| Dec 13 noon | 74 of 74 | 7 | 6 with 4.50/14 | −103,707.40 |
| Dec 31 noon | 18 of 18 | 8 | 7 with 2.50/14 | −333,221.03 |
| Jan 30 noon | 28 of 30 | 6 | 6 with 1/14 | −76,737.25 |

On January 30 the best raw counterfactual was also 1/14, ending at €1,407,177.37 and €66,742.89 below fifth. Rank sensitivity never attained top five on these matched cutoffs. The higher full-sample cash from buffer cuts merits the already separate prospective test. The January and adverse comparisons identify span compression at the original buffer as the stronger recent 60 MW control.

## Reproduce

Run in the pinned `f0b3bba` Python environment. Supply the frozen thermal data directory, same-round native paper directory in the standard local state location, and full named board snapshots. The ledger is opened read-only.

```sh
SFH_THERMAL_DATA="$THERMAL_DATA" "$PINNED_PYTHON" \
  research/methods/thermal_gate/buffer_span.py "$OUTPUT" --board "$BOARD" --end 2026-01-30
```

[Exact replay](buffer_span.py) · [All monthly and era factorial results](buffer-span/summary.csv) · [Common-cutoff full-field ranks](buffer-span/field.csv)
