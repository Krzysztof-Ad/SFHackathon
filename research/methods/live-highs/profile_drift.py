import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from crowd_profile import residual_frame
import hour_block as HB
R = residual_frame(); new = R[R.index >= "2026-11-23"]; day = new.index.normalize()
dev = new.spread - new.spread.groupby(day).transform("mean")
days = day.unique(); blk = pd.Series(np.arange(len(days)) // 21, index=days).reindex(day).to_numpy()
n, blend, _ = HB.blended_targets(10, 150)
print("days", len(days), "| installed-style targets now:", " ".join(f"{v:+.0f}" for v in n))
for b in sorted(set(blk)):
    m = blk == b; prof = dev[m].groupby(new.index[m].hour).mean().reindex(range(24))
    sub = new[m]; pnl = (n[sub.index.hour] * (sub.spread.to_numpy() - 0.0179 * n[sub.index.hour])).sum()
    print(f"block {b} ({day[m].min().date()}..{day[m].max().date()}, {m.sum()//24}d) dev by hour:", " ".join(f"{v:+.0f}" for v in prof), f"| corr with targets {np.corrcoef(prof, n)[0,1]:+.2f} | P&L of today's targets {pnl/1e3:+.0f}k")
