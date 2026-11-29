import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from crowd_profile import residual_frame
R = residual_frame(); new = R[R.index >= "2026-11-23"]
days = new.index.normalize().unique()
print(len(days), "days at 180 MW; last day", days[-1].date())
for name, sub in (("first 30 days", new[new.index.normalize() <= days[29]]), ("days 31-45", new[(new.index.normalize() > days[29]) & (new.index.normalize() <= days[44])]), ("after day 45", new[new.index.normalize() > days[44]])):
    a = sub.resid.groupby(sub.index.hour).mean(); s = sub.spread.groupby(sub.index.hour).mean()
    print(f"{name:14} n days {sub.index.normalize().nunique():2d} mean spread {sub.spread.mean():+6.1f} phys {sub.phys.mean():+6.1f} resid {sub.resid.mean():+6.1f} | resid by hour:", " ".join(f"{v:+.0f}" for v in a))
    print(f"{'':14} spread by hour:", " ".join(f"{v:+.0f}" for v in s))
