"""a4: pool the 2023-2024 zero-team archive with live hours for the hourly spread ridge (walk-forward)."""
import sys, numpy as np, pandas as pd
from pathlib import Path
from quick import G, make_book, grade, blend_with_day
from harness import load
H = Path.home()/".cache/sfhackathon/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
arc = pd.concat([pd.read_parquet(p) for p in sorted((H/"prices_hourly").glob("*.parquet"))])
arc = arc.set_index("delivery_utc").sort_index()
arc = arc[~arc.index.duplicated()]
arc["y"] = arc.realised_price_eur_mwh - arc.day_ahead_price_eur_mwh
_, _, mk = load()
mk = mk.copy(); mk["y"] = np.where(mk.realised_available == 1, mk.settlement - mk.day_ahead, np.nan)
FC = [f"{t}_forecaster_{i}" for t in ("load","wind","solar") for i in range(1,5)] + ["wind_installed_mw","solar_installed_mw","thermal_announced_mw"]
live = mk[FC+["y"]]
extra = G.loc[~G.index.isin(live.index), FC].assign(y=np.nan)
live = pd.concat([live, extra]).sort_index(); live = live[~live.index.duplicated()]
arc = arc.loc[arc.index < live.index.min(), FC+["y"]]
WW = np.array([0.665,0.212,0.053,0.070]); SW = np.array([0.368,0.070,0.374,0.188])
def feats(m):
    lf = m[[f"load_forecaster_{i}" for i in range(1,5)]].to_numpy(); wf = m[[f"wind_forecaster_{i}" for i in range(1,5)]].to_numpy(); sf = m[[f"solar_forecaster_{i}" for i in range(1,5)]].to_numpy()
    L, W, S = lf.mean(1), wf@WW, sf@SW
    X = pd.DataFrame(index=m.index)
    for i in range(4):
        X[f"dL{i}"] = lf[:,i]-L; X[f"dW{i}"] = wf[:,i]-W; X[f"dS{i}"] = sf[:,i]-S
    X["wlev"] = W/m.wind_installed_mw; X["slev"] = S/m.solar_installed_mw; X["util"] = (L-W-S)/m.thermal_announced_mw
    for h in range(24): X[f"h{h}"] = (m.index.hour==h).astype(float)
    return X.fillna(0.0)
XL, XA = feats(live), feats(arc)
yL, yA = live.y.clip(-150,150), arc.y.clip(-150,150)
print("archive rows", len(XA), "spread mean/sd", yA.mean().round(2), yA.std().round(2), "| live", yL.mean().round(2), yL.std().round(2), flush=True)
cols = list(XL.columns)

def ridge(A, y, w, alpha, mu=None, sd=None):
    if mu is None:
        mu = np.average(A, 0, w); sd = np.sqrt(np.average((A-mu)**2, 0, w)) + 1e-9
    Z = (A-mu)/sd; ym = np.average(y, weights=w)
    b = np.linalg.solve((Z*w[:,None]).T@Z + alpha*w.sum()/1000*np.eye(Z.shape[1]), (Z*w[:,None]).T@(y-ym))
    return mu, sd, b, ym

def wf(warc=0.0, alpha=100.0, demean=False, pre=False, alpha2=300.0, cut_days=2):
    pred = pd.Series(np.nan, index=G.index); mon = G.index.to_period("M")
    okA = yA.notna().to_numpy()
    for p in mon.unique():
        start = p.to_timestamp().tz_localize("UTC")
        tr = ((XL.index < start - pd.Timedelta(days=cut_days)) & yL.notna()).to_numpy()
        te = (mon == p)
        Xte = XL.reindex(G.index[te]).to_numpy()
        AL, yl = XL.to_numpy()[tr], yL.to_numpy()[tr]
        AA, ya = XA.to_numpy()[okA], yA.to_numpy()[okA]
        if pre:
            mu, sd, b, ym = ridge(AA, ya, np.ones(len(AA)), alpha)
            rl = yl - (((AL-mu)/sd)@b + ym)
            mu2, sd2, b2, ym2 = ridge(AL, rl, np.ones(len(AL)), alpha2)
            pred[te] = ((Xte-mu)/sd)@b + ym + ((Xte-mu2)/sd2)@b2 + ym2
            continue
        if demean:
            ya = ya - ya.mean() + yl.mean()
        A = np.r_[AL, AA] if warc > 0 else AL; y = np.r_[yl, ya] if warc > 0 else yl
        w = np.r_[np.ones(len(AL)), np.full(len(AA), warc)] if warc > 0 else np.ones(len(AL))
        mu, sd, b, ym = ridge(A, y, w, alpha)
        pred[te] = ((Xte-mu)/sd)@b + ym
    return pred

spread = mk.y.reindex(G.index); ok = spread.notna()
day = G.index.normalize()
def corrs(s):
    s = pd.Series(np.asarray(s), index=G.index)
    hc = np.corrcoef(s[ok], spread[ok])[0,1]
    dd = pd.DataFrame({"s": s[ok], "y": spread[ok]}).groupby(day[ok]).mean()
    return hc, np.corrcoef(dd.s, dd.y)[0,1], float((np.sign(s[ok])*spread[ok]).mean())
print("labels available in G rows:", ok.sum(), "of", len(G), flush=True)
print("G.s_hourly corr h/d/Esign", np.round(corrs(G.s_hourly), 3), flush=True)
VARS = {"live a100": dict(), "live a30": dict(alpha=30), "live a300": dict(alpha=300)}
for w in (0.25, 0.5, 1.0):
    for a in (30, 100, 300):
        VARS[f"pool w{w} a{a}"] = dict(warc=w, alpha=a)
    VARS[f"pool w{w} a100 demean"] = dict(warc=w, alpha=100, demean=True)
VARS["arc-only a100"] = dict(pre=True, alpha=100, alpha2=1e9)
VARS["pre a100 + live a300"] = dict(pre=True, alpha=100, alpha2=300)
VARS["pre a100 + live a100"] = dict(pre=True, alpha=100, alpha2=100)
VARS["pre a300 + live a1000"] = dict(pre=True, alpha=300, alpha2=1000)
P = {}
for k, v in VARS.items():
    P[k] = wf(**v); print(f"{k:28} corr h/d/Esign", np.round(corrs(P[k]), 3), flush=True)
pd.to_pickle(P, "a4_preds.pkl")
