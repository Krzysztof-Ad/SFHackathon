"""r4: add forecast-revision features (live_revisions) to the hourly ridge; walk-forward, book-graded."""
import json, sqlite3, os, sys
import numpy as np, pandas as pd
import physical_tilt as P
from quick import G, make_book, grade, blend_with_day

m = P.m
base_cols = [c for c in P.X if c.startswith(("dL", "dW", "dS", "wlev", "slev", "util", "h"))]
X0 = P.X[base_cols].copy()

con = sqlite3.connect(f"file:{os.path.expanduser('~/.local/state/sfhackathon/live/ledger.sqlite3')}?mode=ro", uri=True)
rv = pd.read_sql("select delivery_utc, rev_json from live_revisions", con)
R = pd.DataFrame([json.loads(j) for j in rv.rev_json], index=pd.to_datetime(rv.delivery_utc, utc=True))
R = R[~R.index.duplicated(keep="last")].reindex(m.index)
has = R.notna().all(1).astype(float)
print("rev coverage on market frame", has.mean(), "on G", has.reindex(G.index).mean())
R = R.fillna(0.0)
day = m.index.normalize()
cap = {"load": m.thermal_announced_mw, "wind": m.wind_installed_mw, "solar": m.solar_installed_mw, "da_res": m.thermal_announced_mw}

def feats(kind):
    F = pd.DataFrame(index=m.index)
    lags = ("1_9",) if kind.endswith("9only") else ("1_9", "1_17")
    for tech in ("load", "wind", "solar", "da_res"):
        for lg in lags:
            c = f"rev_{tech}_{lg}"
            if "raw" in kind or "all" in kind: F[c] = R[c]
            if "sc" in kind or "all" in kind: F[c + "_sc"] = R[c] / cap[tech]
            if "dm" in kind or "all" in kind: F[c + "_dm"] = R[c].groupby(day).transform("mean")
    if "int" in kind:
        F["rw_x_wlev"] = R["rev_wind_1_9"] / m.wind_installed_mw * X0.wlev
        F["rs_x_slev"] = R["rev_solar_1_9"] / m.solar_installed_mw * X0.slev
    F["has_rev"] = has
    return F

y = m.spread.clip(-150, 150)
mon = m.index.to_period("M")

def wf(X, alpha=100.0):
    pred = pd.Series(np.nan, index=m.index)
    for p in mon.unique()[3:]:
        start = p.to_timestamp().tz_localize("UTC")
        tr = (m.index < start - pd.Timedelta(days=2)) & y.notna()
        te = mon == p
        A = X[tr].to_numpy(); mu, sd = A.mean(0), A.std(0) + 1e-9
        Z = (A - mu) / sd; yy = y[tr].to_numpy(); ym = yy.mean()
        b = np.linalg.solve(Z.T @ Z + alpha * len(Z) / 1000 * np.eye(Z.shape[1]), Z.T @ (yy - ym))
        pred[te] = ((X[te].to_numpy() - mu) / sd) @ b + ym
    return pred

sp = m.spread.reindex(G.index); gd = G.index.normalize()
def report(label, s):
    s = s.reindex(G.index)
    s = np.where(s.notna(), s, G.s_hourly).astype(float)
    ok = sp.notna().to_numpy()
    ch = np.corrcoef(s[ok], sp[ok])[0, 1]
    dd = pd.DataFrame({"s": s, "y": sp}, index=G.index).dropna().groupby(lambda i: i.normalize()).mean()
    cd = np.corrcoef(dd.s, dd.y)[0, 1]
    print(f"{label:30} corr_h {ch:.4f} corr_d {cd:.4f}", flush=True)
    r = grade("r4 " + label, lambda sc: make_book(sc, s=blend_with_day(s)))
    return s, r, ch, cd

out = {}
out["base"] = report("base(2d)", wf(X0))
for kind in ["raw", "sc", "dm", "sc_dm", "all", "sc_int", "sc9only", "all_int", "sc_dm_int"]:
    X = pd.concat([X0, feats(kind)], axis=1)
    out[kind] = report(kind, wf(X))
best = max((k for k in out if k != "base"), key=lambda k: out[k][1]["d180"])
for a in (30.0, 300.0):
    X = pd.concat([X0, feats(best)], axis=1)
    out[f"{best}_a{a}"] = report(f"{best} alpha{a}", wf(X, a))
pd.to_pickle({k: (v[1], v[2], v[3]) for k, v in out.items()}, "r4_results.pkl")
pd.to_pickle({k: v[0] for k, v in out.items()}, "r4_variants.pkl")
print("best", best)
