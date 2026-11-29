"""Fit the day-level spread forecast on every released live day and write its deployment coefficients.

Usage: python make_day_coef.py [alpha] -> day_coef.json ({"intercept", "features": {name: [mu, sd, beta]}})
Same model as pred2_search.wf_daily (ridge on standardised day rows, alpha in absolute units), fitted once
on all days with at least 20 released hours. make_profile.py --day adds it to the ladder profile.
"""
import json
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")
import pred2_search as S  # noqa: E402

alpha = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
target = S.yd.reindex(S.F.index)
train = target.notna().to_numpy()
A, y = S.F[train].to_numpy(), target[train].to_numpy()
mu, sd = A.mean(0), A.std(0) + 1e-9
Z = (A - mu) / sd
beta = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
spec = {"intercept": float(y.mean()), "alpha": alpha, "days": int(train.sum()), "last_day": str(S.F.index[train].max().date()),
        "features": {name: [float(m), float(s), float(b)] for name, m, s, b in zip(S.F.columns, mu, sd, beta)}}
with open("day_coef.json", "w") as out:
    json.dump(spec, out)
print("days", spec["days"], "through", spec["last_day"], "features", len(spec["features"]), "intercept", round(spec["intercept"], 3))
