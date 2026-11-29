"""c4: feature/capacity variants of the hourly spread ridge, graded in the book via quick.grade."""
import sys
import numpy as np, pandas as pd
import physical_tilt as P
from quick import G, make_book, grade, blend_with_day

m, X0 = P.m, P.X
base_cols = [c for c in X0 if c.startswith(("dL", "dW", "dS", "wlev", "slev", "util", "h"))]
B = X0[base_cols].copy()
y = P.y
hod = m.index.hour
day = m.index.normalize()

F = {}
blk = [(hod >= a) & (hod < a + 6) for a in (0, 6, 12, 18)]
dis = sum(B[f"dL{i}"] for i in range(4)) - sum(B[f"dW{i}"] for i in range(4)) - sum(B[f"dS{i}"] for i in range(4))
f = pd.DataFrame(index=m.index)
for j, b in enumerate(blk):
    for c, v in (("slev", B.slev), ("wlev", B.wlev), ("util", B.util), ("dis", dis)):
        f[f"{c}_b{j}"] = v * b
F["blocks"] = f
f = pd.DataFrame(index=m.index)
for i in range(4):
    f[f"rW{i}"] = B[f"dW{i}"] / m.wind_installed_mw
    f[f"rS{i}"] = B[f"dS{i}"] / m.solar_installed_mw
    f[f"rL{i}"] = B[f"dL{i}"] / m.L
F["rel"] = f
F["sq"] = pd.DataFrame({"util2": B.util ** 2, "slev2": B.slev ** 2, "wlev2": B.wlev ** 2}, index=m.index)
f = pd.DataFrame(index=m.index)
f["dR"] = m.R.groupby(day).diff().fillna(0.0)
f["dSr"] = m.S.groupby(day).diff().fillna(0.0)
F["ramps"] = f
mo = m.index.month.to_numpy()
F["harm"] = pd.DataFrame({"sin_slev": np.sin(2 * np.pi * mo / 12) * B.slev, "cos_slev": np.cos(2 * np.pi * mo / 12) * B.slev,
                          "sin1": np.sin(2 * np.pi * mo / 12), "cos1": np.cos(2 * np.pi * mo / 12)}, index=m.index)
for k in F:
    F[k] = F[k].replace([np.inf, -np.inf], 0).fillna(0.0)


def wf(X, clipv=150.0, alpha=100.0, start=None, hl=None, huber=None, gap=2):
    """Walk-forward monthly ridge; train rows < month start - gap days. Returns Series over m.index."""
    pred = pd.Series(np.nan, index=m.index)
    mon = m.index.to_period("M")
    Xa = X.to_numpy(); ya = y.clip(-clipv, clipv).to_numpy(); ok = np.isfinite(ya)
    for p in mon.unique()[3:]:
        st = p.to_timestamp().tz_localize("UTC")
        tr = ok & (m.index < st - pd.Timedelta(days=gap))
        if start is not None and (tr & (m.index >= start)).sum() > 2000:
            tr = tr & (m.index >= start)
        te = np.asarray(mon == p)
        A = Xa[tr]; yy = ya[tr]
        w = np.ones(len(yy))
        if hl is not None:
            age = (st - m.index[tr]).total_seconds().to_numpy() / 86400
            w = 0.5 ** (age / hl)
        mu = (w[:, None] * A).sum(0) / w.sum(); sd = np.sqrt((w[:, None] * (A - mu) ** 2).sum(0) / w.sum()) + 1e-9
        Z = (A - mu) / sd
        for it in range(3 if huber else 1):
            ww = w.copy()
            if huber and it > 0:
                r = yy - (Z @ beta + ym)
                ww = w * np.minimum(1.0, huber / np.maximum(np.abs(r), 1e-9))
            ym = (ww * yy).sum() / ww.sum()
            n = ww.sum()
            beta = np.linalg.solve((Z * ww[:, None]).T @ Z + alpha * n / 1000 * np.eye(Z.shape[1]), (Z * ww[:, None]).T @ (yy - ym))
        pred[te] = ((Xa[te] - mu) / sd) @ beta + ym
    return pred


gi = G.index
sp = (m.settlement - m.day_ahead).where(m.realised_available == 1).reindex(gi)
gday = gi.normalize()


def corr(s):
    s = pd.Series(np.asarray(s, float), index=gi); ok = s.notna() & sp.notna()
    hc = np.corrcoef(s[ok], sp[ok])[0, 1]
    a = s[ok].groupby(gday[ok]).mean(); b = sp[ok].groupby(gday[ok]).mean()
    return hc, np.corrcoef(a, b)[0, 1]


def run(label, X, **kw):
    s = wf(X, **kw).reindex(gi).to_numpy()
    s = np.where(np.isfinite(s), s, G.s_hourly.to_numpy())
    hc, dc = corr(s)
    out = grade(f"c4 {label}", lambda sc: make_book(sc, s=blend_with_day(s)))
    print(f"   corr hourly {hc:.4f} daily {dc:.4f}", flush=True)
    out.update(corr_h=hc, corr_d=dc)
    return s, out


if __name__ == "__main__":
    print("live s_hourly corr", corr(G.s_hourly), flush=True)
    stage = sys.argv[1] if len(sys.argv) > 1 else "single"
    res = {}
    if stage == "single":
        res["base"] = run("base gap2", B)
        for k in F:
            res[k] = run(f"+{k}", pd.concat([B, F[k]], axis=1))
        res["era60"] = run("train from 2025-07-31", B, start=pd.Timestamp("2025-07-31", tz="UTC"))
        for hl in (90, 180, 365):
            res[f"hl{hl}"] = run(f"halflife {hl}", B, hl=hl)
        for c in (80, 250):
            res[f"clip{c}"] = run(f"clip {c}", B, clipv=c)
        res["huber"] = run("huber 40", B, clipv=250, huber=40.0)
        for a in (30, 300, 1000):
            res[f"a{a}"] = run(f"alpha {a}", B, alpha=a)
    pd.to_pickle({k: v[1] for k, v in res.items()}, f"c4_res_{stage}.pkl")
    pd.to_pickle({k: v[0] for k, v in res.items()}, f"c4_s_{stage}.pkl")
