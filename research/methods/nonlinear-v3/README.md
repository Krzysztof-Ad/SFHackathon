# Nonlinear V3 sizing increased positions and amplified March’s short bias

On 31 March 2026 delivery days, using a nonlinear price shift on 24 inner MW earned **€3,241 more than native V3** before stress and **€1,437 less** after €5 per changed net MWh. Redeploying 24 outer MW was more effective at reaching large positions but lost €14,905 gross and €43,635 after the same stress. Shifting the entire native price grid earned €15,943 gross and €256 at €5. Applying the signed settlement-feedback sensitivity as well reduced that last advantage to −€2,213. [March hourly auctions](march.parquet) · [March stress, coverage and attribution](march.summary.csv)

### Sizes and cash

Every book kept ten rows and 60 MW on each side. The threshold is strictly above €15/MWh in absolute forecast spread. The nonlinear displacement is €10 × ((|S|−15)/10)^1.35, capped at €20, toward execution on the favored side. The primary book front-loads 24 inner MW across four levels as 10.000, 7.333, 4.667 and 2.000 MW. These are normalized 2.0-to-0.4 linear weights. The fixed-price controls use exactly the same trigger and volumes. The outer alternative moves four outer quotes to shifted inner prices. The center alternative moves all quotes on both sides together and keeps native 6 MW weights. All books stay inside the published price bounds and buys stay at least one tick below sells. [Registered specification](protocol.md) · [Exact implementations](score.py)

| Case | Aug 1–Jan 22 Δ vs V3 | At €5/MWh | March Δ vs V3 | March at €5/MWh | March average favored MW on trigger | March ≥48 MW / 60 MW |
|---|---:|---:|---:|---:|---:|---:|
| Native V3 | — | — | — | — | 28.8 | 20.4% / 6.3% |
| Redistribute inner volume only | +€7,169 | +€3,882 | −€3,011 | −€4,350 | 29.6 | 20.4% / 6.3% |
| **Nonlinear, inner four** | **+€33,450** | **+€24,494** | **+€3,241** | **−€1,437** | **31.6** | **20.4% / 6.3%** |
| Fixed €10, inner four | +€37,552 | +€20,846 | −€2,588 | −€10,191 | 33.3 | 20.4% / 6.3% |
| Fixed €20, inner four | +€40,585 | +€22,775 | −€3,095 | −€11,105 | 33.6 | 20.4% / 6.3% |
| Nonlinear, redeploy four outer rungs | +€266,307 | +€186,914 | −€14,905 | −€43,635 | 46.0 | 67.6% / 42.3% |
| Nonlinear, shift whole center | +€169,725 | +€133,680 | +€15,943 | +€256 | 38.2 | 40.8% / 24.6% |

Native V3 earned €660,709 in the earlier 175 days and €6,896 in March. Each cell measures the change over native on the same days. Volume coverage is the fraction of triggered hours with signed net MW in the predicted direction reaching 48 (80% of cap) or 60 (100%). The primary book changed positions by 1,791 MWh in the earlier period and 936 MWh in March. Because the four inner rungs already account for just 24 MW, moving them did not change either sample’s frequency of reaching 48 or 60 MW. Earlier, outer redeployment attained 48 MW in 65.7% and 60 MW in 38.9% of triggers, versus 13.9% and 3.5% for native. On March hours when the trigger direction actually proved correct, outer redeployment attained 48 MW in 70% and 60 MW in 49%; the inner primary attained 26% and 7%. March whole-center cash after the €5 stress and removing the two best stressed days was −€29,707 relative to V3. [Earlier scores and monthly splits](historical.summary.csv) · [March daily cash](march.daily.csv)

### Why high-day performance changed

The signal fired in 947 of 4,200 earlier hours (439 buys, 508 sells), and correctly predicted the sign of the native settlement premium in 589 (62.2%). In March it fired in 333 of 744 hours, with **one buy and 332 sells**. Direction was correct on 164 (49.2%). On the seven highest mean-settlement days, only three of the 51 triggered hours had the right sign. On the seven lowest days, 72 of 86 did. These are ex-post diagnostics; the books used only gate forecasts. [March scored hours](march.parquet)

| March delivery-day group | Days | Native EUR | Inner Δ | Redeploy outer Δ | Shift center Δ |
|---|---:|---:|---:|---:|---:|
| Top fifth by daily mean settlement | 7 | −€99,590 | −€6,139 | −€59,922 | −€26,768 |
| Bottom fifth by daily mean settlement | 7 | +€165,927 | +€8,368 | +€62,426 | +€41,424 |
| Mean settlement premium above €10/MWh | 14 | −€189,216 | −€6,297 | −€69,999 | −€26,365 |
| Mean settlement premium below −€10/MWh | 11 | +€196,292 | +€8,939 | +€66,007 | +€45,281 |

For the inner primary, incremental March positions earned €20,613 when they moved with the realized spread and lost €17,265 when they went against it. Moving the auction price cost another €107. For outer redeployment the same decomposition is +€121,096, −€135,093 and −€908. The whole-center shift gives +€76,412, −€60,219 and −€250. The decomposition values the signed position difference at native’s own re-cleared spread and separately credits each policy’s own net MW times the clearing-price difference. The three components add exactly to the raw uplift. In the earlier sample, outer redeployment's equivalent amounts were +€499,024, −€228,659 and −€4,058. [Complete attribution by state and month](march.summary.csv) · [Earlier attribution](historical.summary.csv)

For the feedback sensitivity, each paper book’s settlement is adjusted by −€0.01843/MWh for every additional signed net MW relative to the actually submitted book. Under that assumption, March gross uplifts become +€2,866 inner, −€20,081 outer and +€13,474 center. Including the €5 stress gives −€1,812, −€48,811 and −€2,213. The organizer does not disclose the actual settlement response. The unadjusted auctions hold published settlement and rival orders fixed. All price and fill reinsertion checks passed. Equal-price queue bounds produced identical cash for every book. [Source hashes and matched March rounds](march.sources.csv)

### Signal and reproducibility

The supplied walk-forward file ends on January 22, 2026. It contains 175 complete days starting August 1, 2025. For March we independently ran pinned V3 release f0b3bba, training once at the first March gate and using only lag outcomes before D−1 for each forecast. The prediction frame omits same-delivery outcomes. The separate March signal therefore matches the earlier stale-history approximation, while its book was reconstructed after the fact. Running the same reconstruction for January reproduced all 528 overlapping hourly DA and spread forecasts to 4.5 × 10⁻¹⁶ or better with zero trigger differences. Predicted DA plus S correlated 0.982 and 0.975 with the actual native quote midpoint over the two respective blocks; median absolute differences were €5.26 and €5.96/MWh. The actual accepted native quotes, including their pinned shadows during live trials, provide all reference prices and volumes. [March reconstruction](reconstruct.py) · [March frozen reconstruction](march-signal.parquet) · [Earlier signal identity and complete coverage](historical.gaps.json)

Run from this folder with the repository environment. Use the pinned V3 release’s Python for the reconstruction command. Both scored Parquet files already contain each hourly forecast needed to recompute the summary.

```sh
python reconstruct.py 2026-03-01 march-signal.parquet
python score.py /tmp/sfh_analysis/recon.parquet historical.parquet
python score.py march-signal.parquet march.parquet --curves /private/tmp/sfh-thermal-gate/buffer180-fixed/router/curves
python summarize.py historical.parquet march.parquet
```
