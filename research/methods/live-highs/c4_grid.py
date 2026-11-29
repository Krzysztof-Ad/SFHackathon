"""c4 grid: blocks x alpha x half-life; save chosen forecast and deployment coefficients."""
import numpy as np, pandas as pd
from c4_features import B, F, run, y
Xb = pd.concat([B, F["blocks"]], axis=1)
res = {}
for a in (150, 200, 300):
    for hl in (None, 365, 730):
        res[(a, hl)] = run(f"blocks a{a} hl{hl}", Xb, alpha=a, hl=hl)
s = res[(200, None)][0]
pd.DataFrame({"s_hat": s}, index=__import__("quick").G.index).to_parquet("c4_s_hourly.parquet")
tr = y.notna().to_numpy(); A = Xb.to_numpy()[tr]; mu, sd = A.mean(0), A.std(0) + 1e-9
Z = (A - mu) / sd; yy = y.clip(-150, 150).to_numpy()[tr]
b = np.linalg.solve(Z.T @ Z + 200 * len(Z) / 1000 * np.eye(Z.shape[1]), Z.T @ (yy - yy.mean()))
pd.DataFrame({"mu": mu, "sd": sd, "beta": b}, index=Xb.columns).assign(intercept=yy.mean()).to_csv("c4_coef.csv")
print(pd.read_csv("c4_coef.csv", index_col=0).loc[[c for c in Xb.columns if "_b" in c], "beta"].round(2).to_dict())
