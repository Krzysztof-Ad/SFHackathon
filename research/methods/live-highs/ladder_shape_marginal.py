"""Ladder-shape family: marginal value per MW of a buy rung at fair-o / sell rung at fair+o (native clearing, no impact)."""
import numpy as np, pandas as pd
from harness import load
hours, residual, market = load()
x = hours.da - hours.fair; sp = hours.settle - hours.da
grid = np.arange(0, 41, 2.5)
q = np.array_split(np.arange(len(hours)), 4)
hod = hours.index.hour
groups = {"night0-5": hod < 6, "morn6-9": (hod >= 6) & (hod < 10), "solar10-15": (hod >= 10) & (hod < 16), "eve16-23": hod >= 16}
def curve(mask):
    b = [((x[mask] < -o) * sp[mask]).sum() / mask.sum() for o in grid]  # EUR per MW-hour posted, buy at fair-o
    s = [((x[mask] > o) * -sp[mask]).sum() / mask.sum() for o in grid]
    return np.array(b), np.array(s)
rows = {}
allm = np.ones(len(hours), bool)
rows["all"] = curve(allm)
for i, ix in enumerate(q):
    m = np.zeros(len(hours), bool); m[ix] = True; rows[f"Q{i+1}"] = curve(m)
for k, m in groups.items(): rows[k] = curve(np.asarray(m))
print("offset  " + " ".join(f"{o:6.1f}" for o in grid))
for side, j in (("BUY", 0), ("SELL", 1)):
    for k, v in rows.items(): print(f"{side:4} {k:10}" + " ".join(f"{a:6.2f}" for a in v[j]))
# fill probabilities
print("P(buy fill)", " ".join(f"{(x < -o).mean():.2f}" for o in grid))
print("P(sell fill)", " ".join(f"{(x > o).mean():.2f}" for o in grid))
