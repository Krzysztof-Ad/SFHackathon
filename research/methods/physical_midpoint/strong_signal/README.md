# Strong native spread calls and accelerated order prices

The bounded center acceleration earned **€37,320 over native at 60 MW** across 35 dates with released competitor curves. Charging €5 per changed net MWh and dropping the best two dates leaves **€16,065**. On 365 days of 2024 auctions without team orders it earned €112,131, shrinking to **€2,167** on that joint test. At 180 MW the historical archive loses €139,815 after the €5 charge and €127,938 when the assumed settlement response doubles. Both 180 MW comparisons are simulations.

The 70% accuracy and +€26/MWh expected signed spread are plausible for the 100 strong positive hours on the observed competitor sample. They overstate the pooled results. Moving the full center also raises exposure during wrong-sign events. The fixed €20 control reached 80% of capacity much more often and lost an additional €49,185 on adverse 60 MW competitor hours. The primary acceleration lost an additional €13,503 on those same adverse hours.

## Directional forecast

Here signed edge is the forecast direction times the realised settlement-minus-original-clearing spread, before execution. Intervals use 2,000 delivery-day cluster bootstrap draws. They describe variability within each sample. The two markets have different participants, dates and model refit schedules.

| Market and gate call | Hours | Correct sign | Mean signed edge | Hourly SD | 95% interval for mean edge |
|---|---:|---:|---:|---:|---:|
| 2024 archive, absolute forecast ≤€15 | 5,871 | 51.2% | +€2.63 | €51.71 | See signal table |
| 2024 archive, absolute forecast >€15 | 2,889 | 57.6% | +€10.36 | €55.95 | +€5.25 to +€15.55 |
| 2024 archive, forecast >€15 | 320 | 59.4% | +€12.57 | €65.97 | −€1.89 to +€27.42 |
| 2024 archive, forecast <−€15 | 2,569 | 57.4% | +€10.08 | €54.58 | +€4.36 to +€15.80 |
| Released rival books, absolute forecast ≤€15 | 631 | 54.7% | +€4.41 | €53.76 | See signal table |
| Released rival books, absolute forecast >€15 | 209 | 63.6% | +€22.67 | €47.17 | +€11.69 to +€34.06 |
| Released rival books, forecast >€15 | 100 | 75.0% | +€29.12 | €44.30 | +€17.32 to +€45.28 |
| Released rival books, forecast <−€15 | 109 | 53.2% | +€16.75 | €49.12 | −€2.85 to +€36.83 |

The 95% interval for pooled strong-call hit rate was 53.3–61.8% in 2024 and 54.6–72.0% with observed rivals. The signed 10th-percentile outcomes were −€55.39/MWh and −€33.03/MWh respectively.

## Native center, fill and cash controls

Every comparison below uses forecasts with absolute value exceeding €15, and the P&L changes include 1× settlement feedback. Mean is the signed net position in the forecast direction divided by the cap. The next two columns count triggered hours reaching at least 80% and 100% of cap. The stress columns deduct €5 per changed net MWh relative to native, with the final column also removing the two best daily stressed gains.

| Market | Cap | Policy | Mean | ≥80% | Full | Lift | Lift at €5 | €5 ex best two |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| 2024 | 60 | Native | 68% | 42% | 21% | €0 | €0 | €0 |
| 2024 | 60 | Power 1.35 | 78% | 61% | 43% | +€112,131 | +€25,618 | +€2,167 |
| 2024 | 60 | Linear | 79% | 63% | 43% | +€118,439 | +€23,660 | −€1,738 |
| 2024 | 60 | Fixed €10 | 86% | 81% | 45% | +€165,583 | +€9,356 | −€29,469 |
| 2024 | 60 | Fixed €20 | 96% | 96% | 84% | +€196,853 | −€46,460 | −€103,272 |
| 2024 | 60 | Volume only, 40% inner | 81% | 73% | 21% | +€124,781 | +€11,588 | −€10,459 |
| 2024 | 60 | Power 1.35, 40% inner, opposing €20 | 87% | 82% | 43% | +€152,887 | −€14,276 | −€53,287 |
| 2024 | 180 | Native | 67% | 40% | 19% | €0 | €0 | €0 |
| 2024 | 180 | Power 1.35 | 77% | 60% | 41% | +€128,224 | −€139,815 | −€213,802 |
| 2024 | 180 | Linear | 78% | 62% | 41% | +€144,142 | −€147,186 | −€226,998 |
| 2024 | 180 | Fixed €10 | 85% | 79% | 42% | +€117,136 | −€355,803 | −€464,237 |
| 2024 | 180 | Fixed €20 | 96% | 95% | 82% | −€21,853 | −€768,979 | −€941,048 |
| 2024 | 180 | Volume only, 40% inner | 80% | 71% | 19% | +€117,942 | −€225,995 | −€288,571 |
| 2024 | 180 | Power 1.35, 40% inner, opposing €20 | 87% | 80% | 41% | +€50,821 | −€461,966 | −€574,262 |
| Rivals | 60 | Native | 50% | 15% | 2% | €0 | €0 | €0 |
| Rivals | 60 | Power 1.35 | 63% | 42% | 18% | +€37,320 | +€29,307 | +€16,065 |
| Rivals | 60 | Linear | 65% | 42% | 19% | +€40,530 | +€31,555 | +€18,723 |
| Rivals | 60 | Fixed €10 | 74% | 64% | 19% | +€64,721 | +€49,707 | +€31,167 |
| Rivals | 60 | Fixed €20 | 91% | 88% | 70% | +€110,472 | +€85,360 | +€50,306 |
| Rivals | 60 | Volume only, 40% inner | 67% | 52% | 2% | +€42,907 | +€32,465 | +€19,004 |
| Rivals | 60 | Power 1.35, 40% inner, opposing €20 | 77% | 66% | 18% | +€75,364 | +€58,638 | +€34,914 |
| Rivals | 180 | Native | 50% | 13% | 2% | €0 | €0 | €0 |
| Rivals | 180 | Power 1.35 | 62% | 40% | 17% | +€90,049 | +€66,596 | +€31,496 |
| Rivals | 180 | Linear | 64% | 41% | 17% | +€99,912 | +€72,890 | +€37,964 |
| Rivals | 180 | Fixed €10 | 73% | 62% | 15% | +€150,739 | +€106,282 | +€57,192 |
| Rivals | 180 | Fixed €20 | 90% | 86% | 68% | +€260,432 | +€184,962 | +€93,230 |
| Rivals | 180 | Volume only, 40% inner | 66% | 50% | 2% | +€100,424 | +€69,441 | +€30,710 |
| Rivals | 180 | Power 1.35, 40% inner, opposing €20 | 76% | 63% | 17% | +€177,887 | +€128,509 | +€66,785 |

At 60 MW the primary earned €65,111 and €47,019 in the two archive halves, and €8,477 and €28,843 in the earlier and later rival subsets. The worst single-day change versus native was −€12,559 on the archive and −€2,481 on observed rivals. Raising the fixed shift to €20 worsened those adverse days to −€34,305 and −€5,921 in the respective samples. The fixed €20 quote did best on gross rival-book lift but lost €46,460 at €5 turnover stress in 2024. Linear also exceeded the primary's gross euro lift in both samples. These comparisons do not establish a special advantage for exponent 1.35.

At 60 MW the 40% inner volume-only change earned €124,781 before stress on the archive and €42,907 on observed rivals. Applying the pure ten-rung taper gave €110,461 and €35,190 respectively. For 30%, 40% and 50% inner fractions, stressed archive gains after two-day exclusion were −€2,205, −€10,460 and −€18,164. The corresponding rival results were +€14,878, +€19,004 and +€23,047. At threshold €15 the exponents 1.2, 1.35 and 1.5 gave respectively +€113,159, +€112,131 and +€107,678 of gross 2024 60 MW lift. At threshold €12, exponent 1.35 raised the archive lift to +€146,301 but returned −€15,555 after cost and top-two exclusion. The complete table covers both capacities, both thresholds, three exponents, linear/fixed moves, reverse placebo, the sizing variations and both opposing shifts.

**Conditional downside.** At 60 MW the primary lost €313,176 against native in all archive hours when its strong signal was wrong, and gained €425,307 when correct. The analogous observed-rival changes were −€13,503 and +€50,822. Primary long-only accounting at €5 with its two best days removed gave +€8,412 on the archive and +€12,321 on observed rivals. For shorts the values were −€13,890 and −€5,681. Below the fixed threshold all corresponding limits, volumes, fills and cash equal native.

## Definitions and provenance

- The primary adds the signed shift `sign(S) × min(20, 10 × ((abs(S) − τ) / 10)^p)` to both native bid and ask limits, only when the raw pinned forecast strictly exceeds the threshold in absolute value. Use threshold 15 and exponent 1.35. The signed linear control sets exponent to 1. Fixed controls move €10 or €20 in the signal direction. Reverse moves by the equal nonlinear amount against the signal.
- A sizing-only change keeps limits unchanged. On the forecast-favored side it allocates the specified fraction of the hourly cap to the two nearest rungs, tapering in both the inner and outer groups using weights from 2.0 to 0.4. The single taper control normalizes all ten weights together. The opposite side retains native equal quantities. Combined controls additionally move the opposite side €10 or €20 farther out after the whole-center move. Quantities use largest-remainder kW rounding. Every book respects the two separate caps, ten rows per side and inclusive price bounds. The two-inner-rung interpretation is an explicit modeling choice.
- In 2024 the V3 model uses its pinned native source (f0b3bba), two half-year model fits and a recent context with all D−1 day-ahead clears and realised physical/settlement data through D−2 noon. The recovered DA plus spread agrees with previously stored original centers to within €0.000050/MWh. The experiment includes the 365 complete delivery days with 8,760 released settlements. Original archive curves have zero team orders. Adding a new book can change clearing and settlement.
- The separate published-competitor sample includes only 35 complete dates between October 1, 2025 and January 22, 2026 where independently recovered V3 DA plus spread matched the recorded native center to within €0.000051/MWh. The 840 products contain 209 strong calls across 31 dates. The actual 60 MW team book is removed and its official clearing and side fills validated before re-inserting alternatives. Most book replays are hypothetical. Competitors’ own future reactions and their behavior in a true 180 MW phase are unknown.
- In both markets the 1× response adjusts settlement by −€0.01843/MWh per extra net MW against the actual baseline. The actual baseline is zero in the archive and the recorded official net position in live-market data. Double feedback and fixed published settlement are available independently. Each 180 MW book is fully re-cleared. Checking 3,456 policy-hour results against the unbatched per-book curve solver gave maximum discrepancy 1.68×10⁻¹² in price or MW.
- A separate common-hour audit quantified the context difference. Holding January’s fit all year, fresh inputs through D−1 noon give 62.62% and +€15.96/MWh above threshold 15. Delaying the recent input cutoff to D−2 noon gives 59.06% and +€11.52. With January and July refits, fresh and delayed context give 62.29%/+€16.18 and 57.60%/+€10.36 respectively. This book replay uses the last specification. Cap has no influence on this raw directional metric.

[Detailed policy and exposure table](policies.csv) · [Signal uncertainty and split results](signals.csv) · [Daily comparative cash](daily.parquet) · [Archive hourly books’ cash and nets](archive.parquet) · [Residual competitor curves’ hourly results](rival.parquet) · [Native rival-source date coverage](rival-sources.csv) · [Frozen January heads](heads-2024-01-01.parquet) · [Frozen July heads](heads-2024-07-01.parquet)

Reproduce with `archive_heads.py`, `replay.py archive`, `replay.py rival`, `report.py` and `crosscheck.py`. The research cache stores all outputs under `strong-signal`. The scripts use the earlier curve-replay and premium-only V3 studies for archived models and validated source snapshots.
