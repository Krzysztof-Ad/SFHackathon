# Daylight Tight 14 and capped V5 on live 60 MW curves

The fixed combined book applies the original V5 ±€5/MWh translation to the native center at every UTC hour and uses a €14 passive span beyond the €4.50/MWh buffer during 06–17 UTC inclusive. All products keep ten 6 MW rungs. The archive decomposition labels this block daylight without spelling out its hours. This replay takes the previously registered 06–17 definition from the already accepted September 16 trial. The combination retains the original cap5 eligibility, translation and bound fallback. During night the combined quotes are exactly cap5. The standalone daylight control uses native centers. [Archive decomposition](https://github.com/Krzysztof-Ad/SFHackathon/blob/291e952/research/application/v3-vulnerability-and-shift-decomposition.md) · [Prior daylight live verification](https://github.com/Krzysztof-Ad/SFHackathon/blob/60456ae/research/application/first-wider-phase-grading.md)

All 174 calendar days from July 31, 2025 through January 20, 2026 matched official curves and complete 480-row results. The replay checks the original signed forecasts, untrailed quote files, V5 model binary digest, publication time, and training cutoff. Native references come from the registered gate observer, actual accepted native ledger proof when the auxiliary receipt is missing, or the pre-submit V3 shadow when a live trial mixed the prices. The September 12 cap5 and September 16 daylight controls exactly reproduce all 480 live orders. The January 20 check also recovers unmodified night quote identities and 6 MW on every rung. Removing and reinserting the observed own orders verifies published clearing and fills in each hour, and signed cash reconciles to the settlement data.

## Daily EUR results

The €5 and €15 columns charge per absolute incremental signed MWh versus native after exact re-clearing. These stress amounts reflect changes of exposure, including decreases, and keep rivals fixed. Positive gross interaction would mean the combination earned more than the two separate improvements added together.

| Window | Policy | Gross edge | Gross edge excluding best two | €5 stressed edge | €5 stressed edge excluding best two | €15 stressed edge | Worst day | Changed signed MWh |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Jul 31–Sep 30, 62 days | Native V3 | 0 | 0 | 0 | 0 | 0 | −29,424 | 0 |
| Jul 31–Sep 30 | Cap5 | +69,800 | +39,098 | +12,088 | −16,497 | −103,335 | −29,988 | 11,542 |
| Jul 31–Sep 30 | Daylight Tight 14 | +120,944 | +85,032 | +85,144 | +50,842 | +13,542 | −44,416 | 7,160 |
| Jul 31–Sep 30 | Combined | +183,609 | +115,389 | +98,925 | +34,153 | −70,444 | −33,826 | 16,937 |
| Oct 1–Dec 13, 74 days | Native V3 | 0 | 0 | 0 | 0 | 0 | −37,547 | 0 |
| Oct 1–Dec 13 | Cap5 | +49,733 | +23,329 | −19,426 | −43,970 | −157,743 | −43,770 | 13,832 |
| Oct 1–Dec 13 | Daylight Tight 14 | +53,186 | +28,906 | +7,086 | −15,640 | −85,114 | −48,071 | 9,220 |
| Oct 1–Dec 13 | Combined | +88,478 | +44,427 | −21,127 | −62,706 | −240,337 | −57,336 | 21,921 |
| Dec 14–30, 17 days | Native V3 | 0 | 0 | 0 | 0 | 0 | −15,196 | 0 |
| Dec 14–30 | Cap5 | +17,903 | +1,969 | +2,544 | −11,452 | −28,175 | −13,572 | 3,072 |
| Dec 14–30 | Daylight Tight 14 | −2,774 | −13,568 | −13,480 | −23,014 | −34,891 | −17,845 | 2,141 |
| Dec 14–30 | Combined | +7,854 | −15,155 | −17,821 | −37,825 | −69,172 | −20,921 | 5,135 |
| Dec 31–Jan 20, 21 days | Native V3 | 0 | 0 | 0 | 0 | 0 | −25,363 | 0 |
| Dec 31–Jan 20 | Cap5 | −6,630 | −21,252 | −26,455 | −39,247 | −66,104 | −18,515 | 3,965 |
| Dec 31–Jan 20 | Daylight Tight 14 | +28,523 | +2,875 | +15,267 | −8,941 | −11,244 | −31,410 | 2,651 |
| Dec 31–Jan 20 | Combined | +12,585 | −20,007 | −18,864 | −48,287 | −81,762 | −25,255 | 6,290 |

Gross interaction was negative in each window, at −€7,134.94, −€14,441.02, −€7,275.23 and −€9,307.85. The combined drawdown was €151,539.59 in October 1–December 13 versus €90,438.20 for native, and €34,937.44 in the January slice versus €26,274.56 for native. Under a separate €5 charge on every gross fill and settlement feedback of €0.0187 per MW of counterfactual net position change from actual, combined edge was +€123,907.67, +€673.43, −€13,829.00 and −€11,900.67. This feedback is a sensitivity around observed settlement. The organizer's true response to alternate orders remains unknown.

## Matched public returns

| Noon releases ending | Native | Cap5 | Daylight Tight 14 | Combined | gex | aLLMighty aLLMonds | Els Quantre Fantàstics |
|---|---:|---:|---:|---:|---:|---:|---:|
| Oct 1–Dec 13, 74 | 145,468.42 | 200,740.85 | 208,221.40 | 246,087.54 | 553,112.65 | 272,143.00 | 353,091.20 |
| Dec 14–30, 17 | 40,572.31 | 57,770.95 | 39,056.19 | 48,561.92 | 210,189.83 | 172,725.84 | 222,642.63 |
| Jan 1–20, 20 | 144,473.54 | 138,187.13 | 170,649.50 | 156,507.08 | 101,408.96 | −214,997.17 | −84,166.07 |

Public changes reconcile to official hourly cash within €3 for every release. The combination trailed all three peers in October–December and the closest cumulative gap was €26,055.47. The native counterfactual already surpassed the three observed January public returns. These are gate-safe historical replays of one fixed combined policy against released outcomes.

```sh
SFH_THERMAL_DATA="$THERMAL_DATA" uv run python \
  research/methods/thermal_gate/tight14_cap5.py "$OUTPUT" --end 2026-01-20
```

[Replay source](tight14_cap5.py)
