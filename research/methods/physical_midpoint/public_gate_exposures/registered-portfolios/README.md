# Twelve new executable portfolio windows

From November 6 noon to November 18 noon, actual public cash changed by −€24,140 for aLLMighty aLLMonds, −€19,346 for gex and +€121,654 for Els Quantre Fantàstics. Our own accepted books earned +€54,279. The two scorers validated the original 13 complete delivery books needed for the 12 noon-to-noon windows against their predeadline server receipts, with 6.93–16.62 seconds remaining. [Receipts and order hashes](receipt-index.csv) · [Hybrid window scores](hybrid-window-cash.csv) · [Standalone window scores](portfolio-window-cash.csv)

| Paper strategy | Cash | Gross MWh | Daily-close drawdown | Versus leader | Versus gex | Versus Els | Versus actual team |
|---|---:|---:|---:|---:|---:|---:|---:|
| Leader estimate | +€9,417 | 6,694.7 | €30,254 | +€33,557 | +€28,763 | −€112,237 | −€44,862 |
| gex estimate | +€27,989 | 6,976.5 | €23,222 | +€52,129 | +€47,335 | −€93,665 | −€26,290 |
| Els estimate | +€15,097 | 6,423.0 | €23,190 | +€39,237 | +€34,443 | −€106,557 | −€39,182 |
| Own estimate | +€6,616 | 3,459.4 | €7,279 | +€30,756 | +€25,962 | −€115,038 | −€47,663 |
| Top-three hourly median | +€26,001 | 5,603.9 | €16,866 | +€50,141 | +€45,347 | −€95,653 | −€28,278 |
| Original V3 | +€54,279 | 5,123.5 | €11,112 | +€78,420 | +€73,625 | −€67,375 | −€0 |
| Conditional ±€2.50 shift | +€58,918 | 5,195.7 | €10,523 | +€83,058 | +€78,264 | −€62,736 | +€4,639 |
| Reverse shift | +€53,352 | 5,084.9 | €11,027 | +€77,492 | +€72,698 | −€68,302 | −€927 |

Each candidate fell short of at least one actual top-three team over the registered cohort.

The conditional shift earned +€4,639 versus original V3 and +€5,566 versus the reverse. The portfolio cash bounds varied by at most €0.00 under alternative equal-price queue allocation. Each book is independently re-cleared at the published settlement. [Every strategy and peer comparison](comparison.csv) · [Hybrid hourly fills](hybrid-hourly.parquet) · [Standalone hourly fills](portfolio-hourly.parquet)

## €5/MWh adverse move

Debit each paper strategy €5 per filled MWh, including original V3. The public board gives aggregate P&L without competitor gross fills, so the peer columns compare stressed paper cash with observed public cash. [Stress calculations](comparison.csv)

| Paper strategy | Stressed cash | Versus equally stressed V3 | Versus public leader | Versus public gex | Versus public Els | Versus public team |
|---|---:|---:|---:|---:|---:|---:|
| Leader estimate | −€24,056 | −€52,719 | +€84 | −€4,711 | −€145,711 | −€78,336 |
| gex estimate | −€6,893 | −€35,555 | +€17,247 | +€12,453 | −€128,548 | −€61,173 |
| Els estimate | −€17,018 | −€45,680 | +€7,122 | +€2,328 | −€138,672 | −€71,297 |
| Own estimate | −€10,681 | −€39,343 | +€13,459 | +€8,665 | −€132,335 | −€64,960 |
| Top-three hourly median | −€2,018 | −€30,680 | +€22,122 | +€17,328 | −€123,673 | −€56,298 |
| Original V3 | +€28,662 | +€0 | +€52,802 | +€48,008 | −€92,992 | −€25,617 |
| Conditional ±€2.50 shift | +€32,939 | +€4,277 | +€57,080 | +€52,285 | −€88,715 | −€21,340 |
| Reverse shift | +€27,928 | −€734 | +€52,068 | +€47,274 | −€93,727 | −€26,352 |

The hybrid improved on native V3 in 8 of 12 windows. Its best native-relative day gained +€2,621, and dropping that day leaves +€2,017. Its worst relative window cost −€2,623. The alternative stress of €5 per absolute changed net MWh applies to 768.254 MWh and leaves +€797 over native. Pooling the −€1,094 relative cash from the earlier 16 October windows with these twelve gives +€3,544. Both cohorts hold settlement fixed.

The final release includes November 17 afternoon and November 18 morning. The scoring pass retrieved the twelve released November 18 hourly outcomes directly and verified them against the cumulative public mark before the remaining twelve afternoon products settled. [Official score, curve and accepted-book fingerprints](official-sources.csv) · [Original named public standings and their server timestamps](standings/)
