# Native DA with a 25% physical spread

The pinned V3 fair price is its DA forecast plus its spread forecast. The candidate adds one quarter of the difference between the untrailed V5 physical spread and the native V3 spread to every original bid and ask. It retains the original 6 MW row sizes, offsets and all 24 products. A common hourly shift is capped by the room to the price bounds. This is a direct substitute for the spread estimate, with the original DA estimate and ten-row shape held fixed. The whole-price control gives 25% weight to the original V5 quote at the 3rd, 9th, …, 57th cumulative MW on each side. Its 480 rows matched the independent gate receipts on all twelve January 1–12 days. [Pinned V3](https://github.com/Krzysztof-Ad/SFHackathon/blob/f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff/src/strategy.py) · [Exact control parity](whole-price-parity.csv) · [Book construction](books.py)

Native forecasts are reconstructed independently from the original gate inputs, D−2 vintage commodity prompt, revisions and the earlier released market data. Each hourly DA-plus-spread must match the original native inside midpoint within €0.000051/MWh. A day fails over to all 480 exact native quotes when any hour misses. The pure V5 spread comes from the hash-checked original gate forecast. Earlier dates use retrospective V3 reconstructions. The registered January 20–31 cohort records both heads, all four competing books, source hashes and two server clock readings before each deadline. February 1 was separately registered during January 26 after January 24 had no original native reference. [Registration](registration.json) · [Supplemental registration](supplemental-registration.json) · [Native reconstruction](components.py) · [Underlying thermal source](https://github.com/Krzysztof-Ad/SFHackathon/tree/14f0b440b4e1198f3a3b0f42dfa8321a7d8f8cd7/research/methods/thermal_gate)

## Four historical windows

| Dates | Verified days | Cash vs native | Vs native after €5 / €15 per changed net MWh | Cash vs whole-price 25% |
|---|---:|---:|---:|---:|
| October 1–8 | 8/8 | −€4,360 | −€8,333 / −€16,279 | −€2,875 |
| November 1–8 | 6/8 | +€5,160 | +€2,371 / −€3,207 | −€15,830 |
| December 24–31 | 8/8 | +€21,191 | +€17,185 / +€9,174 | −€9,594 |
| January 1–12 | 10/12 | −€22,076 | −€30,572 / −€47,562 | −€8,935 |
| All 36 | 32/36 | −€85 | −€19,348 / −€57,875 | −€37,234 |

The premium book earned €106,164 against native €106,249, whole-price €143,398 and the mirror shift €98,116. It beat native on 21 days but excluding its best day leaves −€9,006. On 768 verified hours, native inferred the settlement spread sign correctly 56.1% of the time, compared with 55.7% for the blend. The blend fixed 36 wrong native signs and changed 39 correct native signs to errors. When the two heads had opposite signs, the cash effect of adjusting only those 233 hours would have been −€16,780 against native, or −€24,455 after a €5 charge. In early January the blend cut sign accuracy from 55.4% to 50.0%. [Every scored hour](historical/hourly.parquet) · [Sign accuracy by window](historical/signs.csv) · [Daily cash](historical/daily.csv) · [All controls and stresses](historical/totals.csv)

Across 33 complete public noon-to-noon windows, the premium correction earned €92,465, native €91,058, whole-price €124,412 and the actual team €90,434. aLLMighty aLLMonds earned −€34,709, gex €307,383 and Els Quantre Fantàstics €140,952. The third-place threshold rose €165,540. Grades remove the accepted team order rows from the published curves, reinsert them to verify official fills and clearing, then re-clear alternatives using published settlement. Settlement changes induced by a different own book remain unobservable. [Matched public windows](historical/peers.csv) · [Re-clear grader](grade.py)


## Preregistered January 20–31

Ten of the twelve scheduled dates had all predeadline source books. January 24 lacked an original native reference and January 28 lacked a frozen V5 receipt. The observer sealed four portfolios for each of the ten eligible days. Only January 20–22 met the native-center reconstruction tolerance. The other seven used the native fallback. This leaves three informative dates for the proposed price change.

The candidate earned €37,898 against €36,382 for native, €33,735 for whole-price 25% and €32,909 for the opposite shift. Its €1,516 cash advantage against native falls to −€119 / −€3,390 under €5 / €15 per changed net MWh. Removing the best day leaves −€10,088. The fixed first and last six scheduled dates each had five eligible receipts: the first supplied the €1,516 advantage, and every eligible day in the latter half used the fallback. On 72 verified hours native signed the spread correctly 65.3% of the time and the blend 62.5%. On the separately registered February 1 date the center also failed its parity check and both native and premium produced the same cash. [All prospective receipts](forward/receipts) · [Cash and stresses](forward/totals.csv) · [Sign estimates](forward/signs.csv) · [Fixed public windows](forward/peers.csv) · [Supplemental date](forward/february1.csv)
