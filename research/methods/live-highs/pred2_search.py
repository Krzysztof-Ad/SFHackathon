"""pred2: day-level spread forecasts vs the live hourly ridge S_hat, graded in the combo book (k=0.5, clip=10)."""
import warnings; warnings.filterwarnings("ignore")
import sys
import numpy as np, pandas as pd
import physical_tilt as P
import combo
from harness import evaluate, FEEDBACK
from sklearn.ensemble import HistGradientBoostingRegressor

hours, residual, m = combo.hours, combo.residual, P.m
day_h = hours.index.normalize()
base_s = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index).fillna(0.0).to_numpy()

# Day-level features use forecasts available for delivery day D at the gate.
cols = [c for c in P.X if c.startswith(("dL", "dW", "dS", "wlev", "slev", "util"))]
X = P.X[cols].copy()
dayi = m.index.normalize()
blk = pd.cut(m.index.hour, [-1, 7, 15, 23], labels=["n", "m", "e"])
F = X.groupby(dayi).mean().add_suffix("_d")
for b in ["n", "m", "e"]:
    F = F.join(X[blk == b].groupby(dayi[blk == b]).mean().add_suffix(f"_{b}"))
# physical aggregates: residual-load-forecast level, spread of forecasters
F["R_d"] = m.R.groupby(dayi).mean() / 1e4
F["dRsum_d"] = (X[[f"dL{i}" for i in range(4)]].sum(1) - X[[f"dW{i}" for i in range(4)]].sum(1)
                - X[[f"dS{i}" for i in range(4)]].sum(1)).groupby(dayi).mean()
dow = pd.get_dummies(F.index.dayofweek, prefix="dow").astype(float); dow.index = F.index
F = F.join(dow).fillna(0.0)
yd = P.y.clip(-150, 150).groupby(dayi).mean()
eRd = m.eR.groupby(dayi).mean()
nh = P.y.groupby(dayi).count()
yd[nh < 20] = np.nan


def wf_daily(Fm, target, alpha=100.0, hl=None, model="ridge"):
    """Monthly expanding walk-forward on day rows; train days < month start - 1 day. Returns per-day prediction."""
    pred = pd.Series(np.nan, index=Fm.index)
    mon = Fm.index.to_period("M")
    for p in mon.unique()[3:]:
        start = p.to_timestamp().tz_localize("UTC")
        tr = (Fm.index < start - pd.Timedelta(days=1)) & target.reindex(Fm.index).notna().to_numpy()
        te = mon == p
        A = Fm[tr].to_numpy(); yy = target.reindex(Fm.index)[tr].to_numpy()
        age = (start - Fm.index[tr]).days.to_numpy()
        w = np.ones(len(A)) if hl is None else 0.5 ** (age / hl)
        if model == "hgb":
            g = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.05, max_depth=3, min_samples_leaf=20,
                                              l2_regularization=1.0).fit(A, yy, sample_weight=w)
            pred[te] = g.predict(Fm[te].to_numpy()); continue
        mu = np.average(A, 0, w); sd = np.sqrt(np.average((A - mu) ** 2, 0, w)) + 1e-9
        Z = (A - mu) / sd; ym = np.average(yy, weights=w)
        W = w / w.mean()
        beta = np.linalg.solve(Z.T @ (Z * W[:, None]) + alpha * np.eye(Z.shape[1]), Z.T @ (W * (yy - ym)))
        pred[te] = ((Fm[te].to_numpy() - mu) / sd) @ beta + ym
    return pred


# Compare auction results against the S_hat book.
cache = {}
def daily_d(s, scale, fb):
    combo.s_hat = s
    r = evaluate(hours, residual, combo.book(scale, k=0.5, clip=10), feedback=fb * FEEDBACK, native_scale=scale)
    return r.pnl.groupby(day_h).sum()

base_res = {(sc, fb): (combo.__setattr__("s_hat", base_s), daily_d(base_s, sc, fb))[1] for sc in (1.0, 3.0) for fb in (1, 2)}


def grade(label, s):
    s = np.nan_to_num(np.asarray(s, float))
    ch = np.corrcoef(s, hours.spread)[0, 1]
    sd_ = pd.Series(s, hours.index).groupby(day_h).mean()
    cd = np.corrcoef(sd_, hours.spread.groupby(day_h).mean())[0, 1]
    out = {"label": label, "corr_h": ch, "corr_d": cd}
    txt = []
    for sc in (1.0, 3.0):
        d = daily_d(s, sc, 1) - base_res[(sc, 1)]
        t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
        h1, h2 = [x.sum() for x in np.array_split(d, 2)]
        l60, l37 = d.iloc[-60:].sum(), d[d.index >= pd.Timestamp("2026-05-26", tz="UTC")].sum()
        d2 = (daily_d(s, sc, 2) - base_res[(sc, 2)]).sum()
        out.update({f"d{int(60*sc)}": d.sum(), f"t{int(60*sc)}": t, f"h{int(60*sc)}": (h1, h2), f"l60_{int(60*sc)}": l60,
                    f"l37_{int(60*sc)}": l37, f"fb2_{int(60*sc)}": d2})
        txt.append(f"{int(60*sc)}MW d {d.sum()/1e3:+6.0f}k t {t:+.2f} H {h1/1e3:+.0f}/{h2/1e3:+.0f} L60 {l60/1e3:+.0f} L37 {l37/1e3:+.0f} fb2 {d2/1e3:+.0f}")
    print(f"{label:38} ch {ch:.3f} cd {cd:.3f} | " + " | ".join(txt), flush=True)
    return out


def to_hours(pd_day, profile=False):
    s = pd_day.reindex(day_h).to_numpy()
    if profile:
        s = s + base_s - pd.Series(base_s, hours.index).groupby(day_h).transform("mean").to_numpy()
    return np.nan_to_num(s)


if __name__ == "__main__":
    res = {}
    res["base"] = grade("baseline hourly ridge", base_s)
    res["base_daymean"] = grade("baseline day-mean", pd.Series(base_s, hours.index).groupby(day_h).transform("mean").to_numpy())
    Fd = F[[c for c in F if c.endswith("_d")] + list(dow.columns)]
    variants = {}
    for name, Fm in (("dmean", Fd), ("dmean+blocks", F)):
        for a in (10.0, 100.0):
            for hl in (None, 120.0):
                variants[f"{name} a{a:g} hl{hl}"] = wf_daily(Fm, yd, a, hl)
    variants["eR-route dmean+blocks a100"] = wf_daily(F, eRd, 100.0) * 0.0184 * 1.0
    variants["hgb dmean+blocks"] = wf_daily(F, yd, model="hgb")
    for k_, v in variants.items():
        res[k_] = grade(k_, to_hours(v))
        res[k_ + " +prof"] = grade(k_ + " +prof", to_hours(v, True))
    pd.DataFrame(res).T.to_pickle("pred2_results.pkl")
    pd.to_pickle(variants, "pred2_variants.pkl")
