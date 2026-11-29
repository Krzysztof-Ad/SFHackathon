# A morning buy did not cover the morning short losses

Native V3 lost **€17,357 across 31 March morning hours** when it finished short and settlement exceeded clearing. The conditional and unconditional 6 MW bid adjustments changed zero fills or euros in all 31. In the 24 short hours with premiums above €10/MWh, native lost €16,757. In five short hours when settlement ranked in the top decile of all 124 March morning products, native lost €5,492. Both adjustments left those losses intact. The 135-day earlier block had the same result across 79 loss-making shorts totaling €68,623. [March short-loss attribution](march.shorts.csv) · [Earlier attribution](historical.shorts.csv)

Moving one bid while leaving sells intact did open some long positions. In March the conditional policy changed ten fills, turning seven flats into 6 MW longs and adding 6 MW to three existing longs. Its bid remained below the native best ask. A price that already filled the native sell was above the amended bid in those hours. [Hourly positions and each book’s clearing price](march.csv)

## Total EUR from the bid

Use exactly the four products starting at 06:00–09:00 Europe/Prague within each UTC delivery day. This is 05:00–08:00 UTC before the March 29 clock change and 04:00–07:00 UTC thereafter. The conditional book raises only the outermost native 6 MW bid when the original V5 forecast physical spread exceeds €5/MWh. Its new ceiling is the day-ahead forecast plus that spread minus €5, capped one tick below the best ask and at the organizer price ceiling. The unconditional control uses exactly the same price calculation in all four hours. [Fixed rule](protocol.md) · [Earlier six-hour UTC implementation](https://github.com/Krzysztof-Ad/SFHackathon/blob/82a4d8f/research/methods/thermal_gate/morning_limit.py)

| Delivery block and bid | Cash lift over V3 | After €5 per changed MWh | Gross, two best days removed | At €5, two best days removed |
|---|---:|---:|---:|---:|
| Earlier 135 days, conditional | +€9,344 | +€127 | +€5,925 | −€3,081 |
| Earlier 135 days, unconditional | +€10,895 | +€1,199 | +€7,084 | −€2,404 |
| March, conditional | +€1,452 | +€1,152 | −€917 | −€1,097 |
| March, unconditional | +€1,173 | +€813 | −€1,195 | −€1,435 |

In the March holdout, full-day cash was €6,896 native, €8,347 conditional and €8,069 unconditional. Conditional changed 14 quotes and 60 MWh of fills. Unconditional changed 122 quotes and 72 MWh. In the previous 29 matched January 17–February 16 days the conditional rule lost €2,330 gross and €4,340 at the €5 stress. The best two days are removed separately at each stress. March was already settled when the rule was frozen, so this is a later-period replay. [March scorecard](march.summary.csv) · [Earlier monthly scores](historical.summary.csv)

## Rank on the public releases

The 30 complete noon windows ending March 2–31 cover 720 products. The conditional book earned −€25,690, unconditional −€25,968, native −€27,141 and our actual book −€27,142. aLLMighty earned −€259,189, gex −€239,204 and Els −€73,312. Substituting the conditional cash in these intervals would narrow the March 31 third-place gap from €138,566 to €137,115 with other teams fixed. We would still be fourth. The earlier 132 matched windows would narrow the February 16 gap from €201,715 to €194,345 and retain sixth place. [March official windows and ranks](march.noon.csv) · [Earlier official windows and ranks](historical.noon.csv)

The scorer removes our accepted book from each released curve, validates reinsertion against actual fills and clearing, and independently re-clears all three alternatives on the same residual market and published settlement. Alternative orders may affect settlement in the live game. All equal-price queue cash bounds coincided. The scorer verifies original V5 gate forecast hashes, training cutoff, native acceptance or pre-acceptance trial shadow, and exact delivery hours. Every March delivery is present. The earlier block lacks January 24 and January 28. [March source fingerprints](march.sources.csv) · [Earlier source fingerprints](historical.sources.csv) · [Missing earlier source days](historical.gaps.json)

From this folder, using the repository Python environment and original local archives:

```sh
python score.py 2025-10-03 2026-02-16 historical.csv
python score.py 2026-03-01 2026-03-31 march.csv --curves /private/tmp/sfh-thermal-gate/buffer180-fixed/router/curves
python summarize.py historical.csv march.csv
```
