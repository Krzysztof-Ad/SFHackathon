"""a4: pooled ridge where archive contributes only the forecaster-disagreement physics; levels/hours are source-specific."""
import numpy as np, pandas as pd
_src=open("a4_pool.py").read(); exec(_src.split("def wf(")[0]); exec("spread ="+_src.split("spread =")[1].split("print(\"labels")[0])
D = [c for c in cols if c[:2] in ("dL","dW","dS")]
LV = [c for c in cols if c not in D]
def aug(X, is_arc, levels_shared):
    own = LV if not levels_shared else [c for c in LV if c.startswith("h")]
    Z = X.copy()
    for c in own:
        Z["A_"+c] = X[c] if is_arc else 0.0
        if is_arc: Z[c] = 0.0
    Z["A_int"] = 1.0 if is_arc else 0.0
    return Z
def wf2(warc, alpha, levels_shared=False):
    XLa, XAa = aug(XL, False, levels_shared), aug(XA, True, levels_shared)
    pred = pd.Series(np.nan, index=G.index); mon = G.index.to_period("M")
    okA = yA.notna().to_numpy(); AA, ya = XAa.to_numpy()[okA], yA.to_numpy()[okA]
    for p in mon.unique():
        start = p.to_timestamp().tz_localize("UTC")
        tr = ((XLa.index < start - pd.Timedelta(days=2)) & yL.notna()).to_numpy(); te = mon == p
        AL, yl = XLa.to_numpy()[tr], yL.to_numpy()[tr]
        A = np.r_[AL, AA]; y = np.r_[yl, ya]; w = np.r_[np.ones(len(AL)), np.full(len(AA), warc)]
        mu, sd, b, ym = ridge(A, y, w, alpha)
        pred[te] = ((XLa.reindex(G.index[te]).to_numpy()-mu)/sd)@b + ym
    return pred
P = pd.read_pickle("a4_preds.pkl")
for w in (0.25, 0.5, 1.0):
    for a in (30, 100):
        for ls in (False, True):
            k = f"phys w{w} a{a}" + (" hrs-only-sep" if ls else "")
            P[k] = wf2(w, a, ls); print(f"{k:28} corr h/d/Esign", np.round(corrs(P[k]), 3), flush=True)
pd.to_pickle(P, "a4_preds.pkl")
