exec(open("r4_rev.py").read().split("out = {}")[0])
v = pd.read_pickle("r4_alpha_variants.pkl")["dm_a300.0"]
pd.DataFrame({"s_hat": v}, index=G.index).to_parquet("r4_s_hourly.parquet")
X = pd.concat([X0, feats("dm")], axis=1); tr = y.notna()
A = X[tr].to_numpy(); mu, sd = A.mean(0), A.std(0) + 1e-9; Z = (A - mu) / sd; yy = y[tr].to_numpy()
b = np.linalg.solve(Z.T @ Z + 300 * len(Z) / 1000 * np.eye(Z.shape[1]), Z.T @ (yy - yy.mean()))
c = pd.DataFrame({"mu": mu, "sd": sd, "beta": b}, index=X.columns).assign(intercept=yy.mean())
c.to_csv("r4_coef.csv"); print(c[c.index.str.startswith(("rev", "has"))])
