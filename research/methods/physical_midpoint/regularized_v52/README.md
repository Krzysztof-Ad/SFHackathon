# Regularized V5.2 on the released 60 MW market

Changing all four V5.2 physical error models to the published regularized HGB settings and blend weights **lost €99,282 versus the original V5.2** from January 1 through March 30 on the 79 accepted delivery dates with complete inputs. The regularized full book earned −€230,183, the legacy full book −€130,902 and native V3 +€166,622. The deduction for a €5 adverse move on each changed net MWh increased the paired deficit to €192,970. The latest 12 eligible March dates lost €23,162 against legacy V5.2. Keep the regularized full book on paper.

## Paired P&L

The policy columns give total cash with the 1× settlement response. Differences compare the regularized and legacy full books. Dates are simulated UTC deliveries. The last two rows repeat subsets from the monthly rows.

| Deliveries | Days | Native V3 | Legacy V5.2 | Regularized V5.2 | 1× difference | 2× difference | Difference at €5/changed MWh |
|---|---:|---:|---:|---:|---:|---:|---:|
| January | 29 | +€174,813 | −€9,668 | +€24,402 | +€34,070 | +€35,805 | −€2,787 |
| February | 20 | +€18,609 | −€87,576 | −€144,785 | −€57,209 | −€55,657 | −€82,660 |
| March 1–30 | 30 | −€26,801 | −€33,657 | −€109,800 | −€76,143 | −€75,078 | −€107,523 |
| All eligible | 79 | +€166,622 | −€130,902 | −€230,183 | −€99,282 | −€94,929 | −€192,970 |
| March 19–30 | 12 | −€78,185 | −€266,554 | −€289,717 | −€23,162 | −€22,753 | −€37,639 |
| Original V5.2 forecast verified | 46 | +€182,174 | −€98,304 | −€118,606 | −€20,303 | −€16,955 | −€80,670 |

The regularized book won on 33 of 79 dates. Its worst daily change versus legacy was −€42,754. Excluding its two best dates gives −€170,969. Removing its two best daily gains after the €5 turnover stress gives −€256,658. It changed 18,738 net MWh relative to legacy. At €15 per changed MWh the loss was €380,348. Charging both books €5 per gross filled MWh instead gives a paired loss of €81,850.

## Forecast accuracy and replay

The regularized spread narrowed pooled mean absolute error from €51.07 to €50.75/MWh and improved R² from −0.106 to −0.086. Directional accuracy was 48.1% for legacy and 48.0% for regularized. In March, the mean realised spread was +€6.32, while the models forecast −€14.48 and −€13.66 respectively. The refit did little to correct that directional error. January gained €34,070 relative to legacy before turnover stress and lost €2,787 after it. February and March lost under either convention.

The author’s published study contains the hyperparameters and archive scores. The repository commit supplies documentation without a serialized regularized model or an executable fitter for that experiment. This study implements the published P1 change on the locally reproduced V5.2 routes. The P2 native-DA residual correction is a separate model change and is outside this comparison. The results are retrospective replays of gate-time data. None of the regularized orders was submitted.

- Each of seven consecutive 14-day training blocks uses the original V5 training table, input schema, fitted DA, Ridge and settlement law. The training table and original model bytes must match the original receipt SHA. The exclusive label cutoff is 36 hours before the first delivery midnight. The latest training labels precede the cutoff. Model artifacts, labels’ last timestamp, number of usable rows per target and fitted-byte hashes are in the seven training receipts.
- Both books use V5.2’s target-specific wind and thermal features. Four old routed wind/thermal model pairs were available. For the final three blocks the equivalent legacy Ridge and HGB were refit on the original training rows. Load and solar use existing native V5 fitted heads. The regularized HGB uses learning rate 0.03, 12 leaves, minimum 100 samples per leaf, L2 30, 150 iterations, fixed seed 17 and disabled early stopping. Ridge shares are 0.8 for wind/load and 0.5 for solar/thermal.
- Gate-time forecasts mask unreleased delivery-day and previous-afternoon physical labels. On every included date, all four old V5 output heads reproduce the sealed original V5 forecast to 0.0000001 MW or better. On 46 dates the recomposed legacy V5.2 spread also reproduces independently sealed V5.2 forecasts to €0.0000001/MWh. On the other 33, the gate inputs and original V5 are preserved and the V5.2 spread is reconstructed. The independently verified 46-day subset lost €20,303 versus legacy V5.2 before stress.
- All books use the same 60 MW per side. The untrailed full V5.2 book uses the existing tapered ten rungs and corrected V5 DA with the physical spread divided by 0.45 and capped at ±€35. Pricing the original V5 premium through the same code must reproduce every original V5 order price and volume. Native uses its predeadline paper book or accepted native payload. The released curve must admit the actual clearing and both observed side fills when the accepted book is reinserted. Each alternative removes actual orders and re-clears against the same released rivals, placing rival orders first at a price tie.
- Cash at the published settlement price is also reported. In the principal comparisons, 1× changes settlement against the net position change vs actual by €0.01843/MWh per additional MW. The 2× calculation doubles that price response. Using the archive author’s €0.0187 coefficient gives the same economic conclusion, −€99,218 relative to legacy at 1× and −€94,802 at 2×. The €5 and €15 changed-MWh stress is additional to the 1× response.
- Missing dates are Jan 24 (native source absent), Jan 28 and Feb 20–27 (original V5 gate capture absent). All 30 March dates are present. The comparison uses the 60 MW market with actual submitted orders and rival curves. It does not establish performance at 180 MW.

[Author’s archive study](https://github.com/Krzysztof-Ad/SFHackathon/blob/1fa10c8101f1c744b4750d1ac9d8a0e4eb8d03b5/research/application/forecast-accuracy-audit-and-regularization.md) · [Pinned local V5.2 routes](https://github.com/Krzysztof-Ad/SFHackathon/blob/916e1693bae783052d9046ca6a9efc1a7e20f1ac/research/methods/thermal_gate/v52.py) · [Period cash and sensitivity](summary.csv) · [Forecast metrics](forecast.csv) · [Daily cash](daily.csv) · [Hourly orders’ outcomes](hourly.parquet) · [Source coverage and hashes](coverage.csv) · [Training receipts](training)

Set `SFH_THERMAL_METHODS` to the pinned thermal methods directory, `SFH_THERMAL_DATA` to the preserved source cache and `SFH_AUCTION_METHODS` to the curve scorer directory. Run `refit.py 2025-12-31 2026-01-14 2026-01-28 2026-02-11 2026-02-25 2026-03-11 2026-03-25` and then `replay.py 2026-01-01 2026-03-30`. Re-fitting checks original inputs and uses one numerical thread. Use the original SQLite ledger read-only and retain the immutable gate receipts.
