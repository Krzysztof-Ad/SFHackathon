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

## Refreshing the previous day's inputs

The €4.69/MWh average shortfall of V3's submitted midpoint against settlement covered 3,912 native 60 MW hours from July 31, 2025 through January 15, 2026. Paired forecasts cover the 3,888 hours from August 1. Their shortfall was €4.60/MWh. Restoring the D−1 inputs raised the reconstructed fair by €2.81/MWh on average. Its clearing forecast fell €3.77 and its spread forecast rose €6.58. Adding the difference to the submitted midpoint moved mean absolute settlement error from €41.01 to €41.42/MWh. The reconstructed stale fair differed from the submitted midpoint by €6.28/MWh in mean absolute terms. [Forecast reconstruction](stale_lag_forecasts.py)

| Native 60 MW cohort | Days | Native P&L | Refresh gain | Gain after €5 per changed net MWh |
|---|---:|---:|---:|---:|
| Aug 1–Jan 15 matched sample | 162 | €580,924 | +€127,377 | −€102,815 |
| Nov 1–Jan 15 subset | 74 | €316,301 | −€37,469 | −€137,285 |
| Jan 16–22 beyond the original result snapshot | 7 | €58,888 | −€1,621 | −€8,745 |

We added the hourly difference between refreshed and stale fair to every submitted rung, kept all volumes and offsets, and re-cleared each alternative against the released curve after removing the team's orders. Reinserting the submitted orders recovered official prices and side fills within 0.002 on all 4,056 hours. The stress charge uses the absolute change from the native signed hourly fill. Both policies use published settlement. Rival responses and settlement feedback remain unknown. August alone contributed €144,073 of the full-sample gain. The seven later days support keeping native V3. [Replay source](stale_lag_replay.py) · [Daily results](stale_lag_daily.csv)

At noon UTC on D−1, the preceding day's auction prices and released outcomes for 00–11 UTC are eligible. The reconstruction uses historical releases and monthly refits. Its stale case drops all D−1 rows and assumes complete D−2 information. Pinned V3 refreshed the cache after submitting and could refit after 24 new completed hours. Its precise per-gate cache and fitted coefficients were not preserved. [Release rules](../../../task/data-and-timing.md) · [Pinned writer](https://github.com/Krzysztof-Ad/SFHackathon/blob/f0b3bba/src/live.py)

To reproduce the daily comparison, use an environment with V3 release `f0b3bba` installed for the forecast script and this branch for the scorer. The first command reads the local historical archive and ledger. The second reads the same ledger, released auction Parquets and recorded cohort dates in the CSV alongside the script. The original private forecast Parquet has SHA-256 `5e3f2b354eb964ca6b013facea5f3a04d157908e650750b65fe1a9b81f6c8720`. Rebuilding after subsequent upstream revisions can change forecasts.

```sh
uv run --project "$V3" --locked python "$STUDY/stale_lag_forecasts.py" "$RECON"
uv run --locked python "$STUDY/stale_lag_replay.py" "$LEDGER" "$CURVES" "$RECON" /tmp/stale-lag-daily.csv
```

## Lower morning sell exposure at 60 MW

The original native V3 book earned €784,456 over 239 completed nontrial days from July 31, 2025 through April 3, 2026. We retained every submitted buy price and volume. At each morning sell price, the alternatives offered either 3 MW in place of 6 MW or zero. The existing attribution window covers 06 through 11 UTC inclusive. The second window covers 06:00–09:59 in Europe/Prague, equivalent to 05:00–08:59 UTC in winter and 04:00–07:59 UTC in summer. Settlement and the observation of a high spread enter scoring only. [Pre-existing time window](https://github.com/Krzysztof-Ad/SFHackathon/blob/8b73d46/research/application/top-three-public-returns.md) · [Auction replay](morning_sell_sizes.py)

| Morning window | Sell volume | Full-book cash | Versus native | After €5 per changed net MWh | Gain excluding best two days | Before March | March 1–April 3 |
|---|---|---:|---:|---:|---:|---:|---:|
| 06–11 UTC | Half | €774,671 | −€9,784 | −€43,865 | −€29,195 | −€1,753 | −€8,031 |
| 06–11 UTC | Zero | €760,241 | −€24,215 | −€92,985 | −€62,968 | −€7,956 | −€16,259 |
| 06:00–09:59 Prague | Half | €751,514 | −€32,942 | −€53,301 | −€39,751 | −€12,104 | −€20,838 |
| 06:00–09:59 Prague | Zero | €715,705 | −€68,750 | −€109,869 | −€82,367 | −€26,247 | −€42,504 |

The 34 March and April days show the cost of protecting against a positive settlement spread. With no 06–11 UTC sells, the team saved €70,163 when settlement exceeded clearing by more than €50/MWh and €16,929 when spread was between €0 and €50. It gave up €103,350 on negative-spread hours. In the Prague window those amounts were €6,422, €12,396 and €61,322. Halving sells in the UTC window saved €34,832 on the high-spread hours, at a cost of €51,252 on negative-spread hours. April 1–3 alone cost €4,897 for the half-size UTC taper and €2,529 for the Prague taper. [All periods, volumes and spread ranges](morning_sell_summary.csv)

Across 177 complete public noon-to-noon score changes, actual native books earned €422,241 and the published third-place threshold rose €422,601. The UTC alternatives earned €412,277 at half volume and €395,901 at zero after estimated signed feedback. For 33 windows wholly in the March/April period, the native book earned €27,501, the UTC alternatives earned €25,826 and €22,565, and the third-place threshold fell €116,820. These estimates hold opposing orders fixed, remove the team's original orders, reconcile their reinsertion and re-clear each variant at a uniform price. The optional feedback term is −0.0187 × candidate net × change in net relative to actual. These results price the upside protection of unconditional size cuts. [Matched scoreboard windows](morning_sell_public.csv) · [Report source](morning_sell_report.py)

## Moving only the first morning sell rung

The primary variant moves the innermost 6 MW ask to the existing third ask. The remaining nine sell levels and all ten buy rungs keep their prices and volumes. The candidate still offers 60 MW on the sell side. The control moves the same 6 MW to the farthest ask. We re-cleared both changes on the final auctions of 243 nontrial days with complete official native books between July 31, 2025 and April 7, 2026. Each affected auction reproduced native clearing and both filled sides within 0.002 on reinsertion. [Ladder replay](morning_sell_sizes.py)

| First ask to third ask | Native full-book P&L | Gain | Gain after feedback | Feedback less €5 per changed net MWh | Gain without two strongest days |
|---|---:|---:|---:|---:|---:|
| Prague 06:00–09:59, all 243 days | €843,193 | +€674 | +€710 | −€1,834 | −€767 |
| Prague, March | €6,896 | −€283 | −€276 | −€905 | −€1,011 |
| Prague, April 1–7 | €127,506 | −€657 | −€657 | −€717 | −€657 |
| 06–11 UTC, all 243 days | €843,193 | +€6,137 | +€6,184 | +€2,757 | +€3,148 |
| 06–11 UTC, March | €6,896 | +€3 | +€13 | −€737 | −€1,166 |
| 06–11 UTC, April 1–7 | €127,506 | −€2,161 | −€2,159 | −€2,309 | −€2,161 |

**Prague mornings in March.** Native short positions lost €17,357 in positive-spread products and earned €54,474 in negative-spread products. Moving just the first 6 MW to the third ask recovered €1,433 (8.3%) of the upside loss, including €445 when spread exceeded €50/MWh. It sacrificed €1,716 on profitable negative spreads. The farther control recovered €4,557 but gave up €10,428, costing €5,871 overall. In April 1–7 the primary repricing recovered none of the €4,684 positive-spread short losses and gave up €657 of the €22,496 earned from negative-spread shorts. The March loss was already known when the rule was proposed. These are retrospective comparisons. [All control and attribution rows](morning_sell_rung_summary.csv)

Across 181 complete public noon-to-noon windows, native earned €501,335 and the published third-place threshold rose €465,294. The primary Prague rule earned €501,369 after estimated feedback, €34 above native, and the primary UTC rule earned €503,746. Before March the all-day fixed-settlement gains were €1,614 for Prague and €8,295 for UTC. Neither later month improved Prague earnings. Rival pricing and settlement response remain uncertain. [Public score reconciliation](morning_sell_rung_public.csv) · [Report generator](morning_sell_rung_report.py)
