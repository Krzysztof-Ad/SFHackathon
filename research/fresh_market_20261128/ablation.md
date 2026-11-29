# Conditional strategy signal ablation

The full book earned €716,770 on the 20 MW validation replay. Masking all three commodity quotes raised P&L to €899,030, a €182,260 gain across 165 delivery days. That variant improved in five of the six calendar months represented, including a partial April. Masking both wind forecast levels and wind revisions lowered P&L to €598,014, a €118,757 drop with wide uncertainty.

| Inputs masked | Replay P&L (€) | Full minus masked (€) | Paired 95% interval (€) |
|---|---:|---:|---:|
| None | 716,770 | 0 | — |
| CO₂ | 902,230 | −185,460 | [−372,269, +53] |
| Coal | 802,548 | −85,777 | [−179,595, +28,988] |
| Gas | 886,938 | −170,168 | [−337,755, +9,890] |
| All commodity quotes | 899,030 | −182,260 | [−356,503, −8,697] |
| Wind revisions | 704,289 | +12,481 | [−152,960, +177,893] |
| Solar revisions | 835,786 | −119,016 | [−292,027, +50,319] |
| Load revisions | 818,639 | −101,869 | [−356,073, +113,398] |
| All revisions | 765,865 | −49,095 | [−273,635, +178,511] |
| All recent forecast errors | 649,465 | +67,305 | [−163,370, +379,484] |
| Announced thermal and derived headroom | 861,698 | −144,928 | [−305,011, +25,871] |
| Wind forecast levels | 695,165 | +21,606 | [−219,344, +263,546] |
| Solar forecast levels | 692,138 | +24,632 | [−155,372, +205,184] |
| Wind forecast levels and revisions | 598,014 | +118,757 | [−125,685, +391,177] |

Positive differences favor the full book. Masking forecast levels also makes the auction model's derived net load and headroom missing. The joint wind mask leaves the recent wind error input available.

- **Commodity quotes merit the first repeat check.** CO₂ had the largest single-quote removal gain, with an interval that narrowly spans zero. The single-quote gains should not be added together. On eligible training and validation delivery days the Spearman correlations were 0.51 for CO₂ and gas, 0.33 for CO₂ and coal, and 0.79 for coal and gas. These quotes enter the auction stage, so refitting can change expected clearing prices, cross-fitted auction surprises, and the resulting limits. The results measure a dependence of this model and replay on the quotes. Correlated inputs and coupled refits limit attribution to any one commodity.
- **Keep wind forecasts and revisions in the frozen book.** The joint mask had the largest estimated P&L loss of the weather ablations, while each wind-only mask had a much smaller point estimate. The interval spans gains and losses and the derived auction inputs change with the wind-level mask. Those limitations make the joint estimate unsuitable as a standalone wind trading rule.
- **Recent forecast errors and announced thermal are secondary checks.** Removing recent errors lowered P&L by €67,305, while removing announced thermal and headroom lifted it by €144,928. Thermal's gain came mostly from May (€137,043). Removing solar or load revisions also helped on the aggregate, with wide intervals and a sign that varied by month. This replay supports keeping the comparison frozen and pre-specifying any future experiment that changes these inputs.

## Replay and uncertainty

Each ablation set the named raw gate features to missing in both training and prediction, then ran the frozen conditional model with the same hyperparameters and frozen cutoff. Training used eligible hourly labels strictly before 2024-04-18 00:00 UTC. Validation covered 2024-04-19 through 2024-09-30 UTC, with 24 labeled hours on every included day. The 3,960 replayed zero-book auction prices reproduced the published marks exactly. Replay inserted each book at a common 20 MW per-side cap, recomputed its clearing and fills against organizer curves and kept realized settlement prices fixed. Team competition and settlement response can change realized performance.

For each of 10,000 draws, the moving-block bootstrap samples blocks of seven contiguous UTC delivery days and truncates the concatenated blocks to 165 days. The full and masked books use the same sampled days. They are exploratory pointwise intervals without multiple-comparison adjustment, conditional on the frozen training window and historical replay. Evaluation used the validation period only.

Reproduce from the repository root with `uv run --locked python research/fresh_market_20261128/ablation.py`. The script prints the full results, filled volume and paired monthly differences. [Ablation script](ablation.py) · [Frozen comparison](compare.py) · [Competition task and data](../../task/README.md)
