"""Rival elastic volume within +/-w EUR of the team-free (our-book-removed) clearing price, by month."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load
hours, residual, _ = load()
R = pd.read_pickle("/tmp/rival_R.pkl")
out = []
for i, (p, s, d) in enumerate(residual):
    p0 = R.p0.iloc[i]; r = {}
    for w in (5, 15):
        r[f"sup{w}"] = np.interp(p0 + w, p, s) - np.interp(p0 - w, p, s)
        r[f"dem{w}"] = np.interp(p0 - w, p, d) - np.interp(p0 + w, p, d)
    out.append(r)
C = pd.DataFrame(out, index=hours.index)
print(C.groupby(hours.index.strftime("%Y-%m")).median().round(0))
