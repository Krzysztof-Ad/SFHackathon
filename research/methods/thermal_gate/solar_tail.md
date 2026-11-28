# Morning PV underproduction and the settlement spread

In the 420 products from 06–11 UTC inclusive on July 31–October 8, 2025, realized spreads averaged +€82.76/MWh when solar output landed below its gate-forecast 20th-percentile error, and −€4.30 otherwise. Actual underproduction is known after delivery. Before bidding, the group with high modeled downside experienced a tail event in 17.2% of hours compared with 13.2% in the lower-risk group. This limits the value of the strong relationship seen after settlement.

## Chronology and price models

The PV mean and quantile models fit 3,096 hours ending May 30, 2024. Their input is the DA-weighted solar forecast relative to capacity, its difference from the four-provider mean, provider disagreement, the 1–9-hour forecast revision, D−1 same-hour and morning PV errors, hour and seasonal cycle. All price features use D−1 noon UTC. The latest realized input, the previous day's 11–12 UTC product, ends at the gate. Products from the delivery morning never enter the predictor as realized signals. Gate snapshots are explicitly masked before constructing features. A full intervening date separates consecutive fitting stages. [Model implementation](solar_tail.py)

A further 726 hours ending September 29, 2024 calibrate 20th-quantile bias and the mean deviation below that quantile in two bins split at the earlier training median forecast solar capacity factor of 0.2985. Expected shortfall is calibrated quantile plus mean observed residual below it. A pair of regularized direct settlement-spread regressions use 1,086 subsequent hours ending March 30, 2025. Both see the forecast mean PV error in GW, residual demand relative to available thermal capacity, wind and load forecast biases, the previous morning spread, hour and season. The second also sees the mean-to-lower-tail gap in GW and its interaction with the historical non-floor condition. The existing low-price proxy is forecast residual demand divided by announced thermal capacity ≤0.185. The threshold for elevated solar risk is the price-training upper quartile gap of 3.263 GW. [Training and source fingerprints](manifest.json)

On April 1–July 30, 726 subsequent morning products, the observed quantile violation rate was 20.2%. Actual average error among violations was −3.58 GW versus −3.33 GW forecast. The spread was +€46.42/MWh in realized tail hours and −€16.74 otherwise. In the later 420-hour evaluation, coverage shifted to 15.5%, with −3.95 GW actual versus −3.88 GW forecast on violations. Direct spread RMSE fell modestly from 63.62 to 62.90 EUR/MWh on the later sample, and hourly correlation rose from −0.002 to 0.042. The average later spread forecast remained high at €23.31/MWh versus €9.17 realized.

## Same-market 60 MW comparison

The 70-day July 31–October 8 test uses original gate snapshots and original native books or pre-submission trial shadows. Both direct models use the same V5 DA forecast, spread divided by 0.45 with ±€35/MWh reach from DA, and a maximum ±€5/MWh translation of original native limits. They replace the existing clipped-V5 center only during the six morning products, preserving the same ten 6 MW rungs per side. Outside the morning they use the original capped policy. Each replay removes the actually submitted orders and checks that reinsertion reproduces official clearing and both sides' fills. It holds opponents and the realized price common.

| Comparison | Change in EUR | First / second 35 days | Change excluding best day |
| --- | ---: | ---: | ---: |
| Capped V5 over native V3 | +73,470 | +64,193 / +9,278 | +58,088 |
| Direct mean over capped V5 | +2,256 | −7,333 / +9,589 | −3,626 |
| Direct tail over capped V5 | +1,418 | −8,419 / +9,837 | −4,464 |
| Direct tail over direct mean | −838 | −1,085 / +248 | −3,700 |

The added tail terms changed cash relative to the direct mean in only 26 of 420 morning products. The full-morning replacement lacks independent economic support.

## Floor and downside coincidence

The forecast floor indicator and high downside coincided in 78 of the 420 evaluation hours. Their average spread was +€20.47/MWh. The direct-tail translation gained €8,259 relative to capped V5 in this cell. It lost €8,175 in the 160 hours with high downside and a non-floor DA outlook. In the earlier 726-hour check, the same joint signal selected 121 hours with +€6.27 mean spread versus −€6.00 in its complement. The earlier sample supplies additional price evidence but did not have the same official 60 MW native orders. The joint rule's 70-day trading gain had +€880/+€7,379 halves, €4,098 excluding the best date, 10 winning and six losing changed-cash dates. The best date contributed €4,162 and the worst lost €3,439.

The group-specific trading rule was selected after observing these results. It uses the direct-tail translation in flagged morning products and retains capped V5 everywhere else. The registration was written November 28 at 23:37:24.806 UTC before the first eligible simulated delivery date, October 15. Its first 24-product book was sealed at 23:38:13.925 UTC and had zero flagged products. The research observer uses the signed native/€5 baseline, registered V5 forecast and frozen PV model. Run `solar_tail_watch.py watch` to capture and `solar_tail_watch.py grade` to replay sealed books. Private model, exact snapshots, scored hours and receipt records are under `$SFH_THERMAL_DATA/morning-pv-tail`. [Forward observer and grader](solar_tail_watch.py)
