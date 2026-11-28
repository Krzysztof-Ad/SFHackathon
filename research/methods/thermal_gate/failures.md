# Why V3 missed particular settlements

A V3 trade loses when its filled side disagrees with settlement minus clearing. On 24 April and 23 May 2025, its limits placed the wrong exposure around a large midday solar forecast error. The trailed thermal book forecast the correct direction on both dates. On 21 May both books sold into a shortage. Gate-time information can support a directional forecast, while the magnitude of the later solar error remains uncertain.

| Released day, 20 MW per hourly side | Average clearing → settlement (EUR/MWh) | V3 buys / sells (MWh) | Trailed buys / sells (MWh) | V3 EUR | Trailed EUR | Physical EUR |
|---|---:|---:|---:|---:|---:|---:|
| 24 April, reconstructed | 109.6 → 46.8 | 200 / 101 | 0 / 460 | −19,916 | +29,572 | +24,091 |
| 23 May, predeadline books | 47.9 → 80.7 | 100 / 260 | 420 / 0 | −4,690 | +15,335 | +12,246 |
| 21 May, predeadline books | 78.9 → 147.4 | 20 / 400 | 0 / 440 | −22,563 | −27,286 | −24,298 |
| 9 May, reconstructed | 83.1 → 20.5 | 0 / 440 | 20 / 220 | +28,051 | +13,128 | +24,610 |

## Two hours that changed the result

- On 24 April at 11:00 UTC, V3's buy limit of €110.55 exceeded the €108.90 clearing price. It bought 20 MWh. The trailed model's €96.08 offer and the physical model's €105.21 offer each sold 20 MWh on replacement. Settlement was −€82.45/MWh. Replacing V3 gained €7,644 on that hour. Solar exceeded its gate-weighted forecast by 7,423 MW. The frozen physical regression associates that surprise with −€144/MWh of the realised €191/MWh shortfall. It had anticipated only −€1.4/MWh from solar, but expected excess wind also favored selling.
- On 23 May at 10:00 UTC, V3's €5.67 bid fell below clearing of €9.02 and its €14.67 offer stayed unfilled. Both challengers bought 20 MWh and gained €3,889 when settlement reached €203.49. Actual solar and wind fell short of forecast by 7,298 MW and 2,523 MW. Realised thermal availability also fell 2,260 MW short. The frozen regression associates these differences with +€141, +€48 and +€24/MWh respectively, while load contributed −€17/MWh. Before the gate the physical model expected a solar contribution of +€29/MWh. These are model attributions using released fundamentals. The organiser does not publish the settlement equation.

## Where the difference came from

For each hour, share the smaller filled quantity when both policies trade the same side. Value added or removed positions at the published settlement spread. Attribute the remainder to the two counterfactual clearing prices. The five terms sum to the paired curve P&L change at every hour. This holds realised settlement fixed, as in the main replay. V3's archived bid/offer midpoint is its forecast of fair settlement. The original live ledger lacks separate V3 clearing and spread predictions for most dates. [Decomposition and hourly limits](explain.py)

| Challenger gain against V3, EUR | Added winners | Added losers | Avoided losses | Forgone winners | Clearing-price effect | Total |
|---|---:|---:|---:|---:|---:|---:|
| Trailed, 24 April | +28,813 | −245 | +21,256 | −245 | −91 | +49,488 |
| Physical, 24 April | +23,078 | 0 | +21,256 | −245 | −82 | +44,007 |
| Trailed, 23 May | +16,834 | −1,549 | +6,475 | −1,631 | −104 | +20,025 |
| Physical, 23 May | +12,084 | 0 | +6,547 | −1,695 | −1 | +16,936 |
| Trailed, 21 May | 0 | −2,170 | 0 | −2,553 | 0 | −4,723 |
| Trailed, 9 May | 0 | −1,555 | +601 | −13,968 | 0 | −14,923 |

## A gate-known switch

Before scoring the switch on 28 November at 22:09 UTC, we fixed the following rule. Use trailed thermal for all 24 products when the median absolute difference between the corrected and static DA forecast exceeds €4.50/MWh. Use V3 otherwise. The threshold equals the original V3 bid/offer buffer. Each correction uses only earlier D−1 through D−7 cleared auctions and the current gate's outlook and prices. A threshold search would contaminate this test. [Decision function](switch.py)

| Cohort | Days switched | Switched EUR | Versus V3 | Versus always trailed | Versus V3, best day removed |
|---|---:|---:|---:|---:|---:|
| 12 April–10 May, reconstructed | 7/29 | +20,182 | +2,191 | −809 | −7,661 |
| 13 May–7 June, predeadline component books scored after rule selection | 10/26 | +211,592 | +19,030 | −43,490 | +9,759 |

The typical daily switching advantage was €0 in both cohorts. The gate retained V3 on 24 April and 23 May because median DA corrections were only €2.21 and €1.83. The prior-auction correction is insufficient to recognize these future settlement shocks. 11 June is the first book whose predeadline receipt records both the chosen policy and trigger magnitude. No live trading rule changed.

To reproduce, run `score.py` and `score.py --forward` first. Then use `explain.py history --end 2025-05-10 --dates 2025-04-24 --fundamentals 2025-04-24T11:00` and `explain.py forward --end 2025-06-07 --dates 2025-05-23 --fundamentals 2025-05-23T10:00`. [Threshold and model fit](README.md)
