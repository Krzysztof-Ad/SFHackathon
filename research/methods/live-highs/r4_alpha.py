import sys; sys.argv=["x"]
exec(open("r4_rev.py").read().split("out = {}")[0])
res = {}
for a in (300.0, 1000.0, 3000.0):
    res[f"base_a{a}"] = report(f"base alpha{a}", wf(X0, a))
    res[f"dm_a{a}"] = report(f"dm alpha{a}", wf(pd.concat([X0, feats("dm")], axis=1), a))
res["dm9_a300"] = report("dm9only alpha300", wf(pd.concat([X0, feats("dm9only")], axis=1), 300.0))
pd.to_pickle({k: v[0] for k, v in res.items()}, "r4_alpha_variants.pkl")
pd.to_pickle({k: (v[1], v[2], v[3]) for k, v in res.items()}, "r4_alpha_results.pkl")
