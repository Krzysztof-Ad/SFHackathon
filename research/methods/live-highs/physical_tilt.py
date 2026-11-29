"""Physical tilt family: point-in-time spread predictor S_hat from gate forecasts + lagged realised errors.

Walk-forward ridge (expanding window, refit monthly) on all live hours since 2024-12-31.
Then tilt V3 books: center = fair + k*S_hat, on native and tight14 ladders, at 60 MW and 180 MW proxy.
"""
import numpy as np
import pandas as pd
from harness import load, evaluate, native_book, ladder_book, summarize, FEEDBACK, NATIVE_OFFSETS

hours, residual, market = load()
m = market.copy()
WW = np.array([0.665, 0.212, 0.053, 0.070]); SW = np.array([0.368, 0.070, 0.374, 0.188])
lf = m[[f"load_forecaster_{i}" for i in range(1, 5)]].to_numpy()
wf = m[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy()
sf = m[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy()
m["L"] = lf.mean(1); m["W"] = wf @ WW; m["S"] = sf @ SW
m["R"] = m.L - m.W - m.S
m["eL"] = m.demand_mw - m.L; m["eW"] = m.wind_mw - m.W; m["eS"] = m.solar_mw - m.S
m["eR"] = m.eL - m.eW - m.eS
m["spread"] = m.settlement - m.day_ahead
X = pd.DataFrame(index=m.index)
for i in range(4):
    X[f"dL{i}"] = lf[:, i] - m.L; X[f"dW{i}"] = wf[:, i] - m.W; X[f"dS{i}"] = sf[:, i] - m.S
X["wlev"] = m.W / m.wind_installed_mw; X["slev"] = m.S / m.solar_installed_mw
X["util"] = m.R / m.thermal_announced_mw
hod = m.index.hour
for h in range(24):
    X[f"h{h}"] = (hod == h).astype(float)
# Lagged realised errors (point-in-time): D-1 hours 00..11 mean; D-2 full-day mean and same-hour value.
day = m.index.normalize()
morning = m[m.index.hour < 12].groupby(day[m.index.hour < 12])[["eL", "eW", "eS", "eR", "spread"]].mean()
full = m.groupby(day)[["eL", "eW", "eS", "eR", "spread"]].mean()
d1 = morning.reindex(day - pd.Timedelta(days=1)).to_numpy()
d2 = full.reindex(day - pd.Timedelta(days=2)).to_numpy()
for j, c in enumerate(["eL", "eW", "eS", "eR", "spread"]):
    X[f"m1_{c}"] = d1[:, j]; X[f"d2_{c}"] = d2[:, j]
sh = m[["eR", "spread"]].shift(48)  # same hour D-2
X["sh2_eR"] = sh.eR.to_numpy(); X["sh2_spread"] = sh.spread.to_numpy()
# day-ahead D-1 mean minus D-2 (known) - a crude level feature
X = X.fillna(0.0)
y = m.spread

def walk_forward(target, alpha=10.0):
    pred = pd.Series(np.nan, index=m.index)
    months = m.index.to_period("M").unique()
    mon = m.index.to_period("M")
    for p in months[3:]:
        start = p.to_timestamp().tz_localize("UTC")
        # training: realised before D-2 of the earliest test day => rows < start - 1 day
        tr = (m.index < start - pd.Timedelta(days=1)) & target.notna()
        te = mon == p
        A = X[tr].to_numpy(); mu, sd = A.mean(0), A.std(0) + 1e-9
        Z = (A - mu) / sd; yy = target[tr].to_numpy()
        ym = yy.mean()
        beta = np.linalg.solve(Z.T @ Z + alpha * len(Z) / 1000 * np.eye(Z.shape[1]), Z.T @ (yy - ym))
        pred[te] = ((X[te].to_numpy() - mu) / sd) @ beta + ym
    return pred

if __name__ == "__main__":
    for alpha in (10.0, 100.0):
        p = walk_forward(y.clip(-150, 150), alpha)
        pr = walk_forward(m.eR, alpha) * 0.0184
        hh = p.reindex(hours.index); hr = pr.reindex(hours.index)
        print(f"alpha={alpha} corr S_hat(spread) {np.corrcoef(hh, hours.spread)[0,1]:.3f}  "
              f"corr eR-route {np.corrcoef(hr, hours.spread)[0,1]:.3f}  "
              f"daily corr {np.corrcoef(hh.groupby(hours.index.normalize()).mean(), hours.spread.groupby(hours.index.normalize()).mean())[0,1]:.3f}")
    s_hat = walk_forward(y.clip(-150, 150), 100.0).reindex(hours.index)
    s_hat.rename("s_hat").to_frame().to_parquet("s_hat.parquet")
    # Incremental value given x = da - fair bins
    x = hours.da - hours.fair
    bins = pd.cut(x, [-1e9, -18, -4.5, 4.5, 18, 1e9])
    D = pd.get_dummies(bins).astype(float).to_numpy()
    for name, M in (("bins", D), ("bins+S", np.c_[D, s_hat])):
        b, *_ = np.linalg.lstsq(M, hours.spread.to_numpy(), rcond=None)
        r = hours.spread.to_numpy() - M @ b
        print(name, "R2", 1 - r.var() / hours.spread.var(), "coef", np.round(b, 3))
    # Daily-clustered t for S_hat coefficient
    b, *_ = np.linalg.lstsq(np.c_[D, s_hat], hours.spread.to_numpy(), rcond=None)
    print("S_hat by quarter of corr:", [round(np.corrcoef(a, b_)[0, 1], 3) for a, b_ in
          zip(np.array_split(s_hat.to_numpy(), 4), np.array_split(hours.spread.to_numpy(), 4))])
    print("S_hat mean/std", s_hat.mean(), s_hat.std())

    base = evaluate(hours, residual, native_book(hours))
    base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
    T14 = 4.5 + 14 * np.linspace(0, 1, 10) ** 1.35
    mw = hours.cap.iloc[0] / 10
    for lad_name, off in (("native", NATIVE_OFFSETS), ("tight14", T14)):
        for k in (0.0, 0.5, 1.0, 2.0, 3.0):
            if lad_name == "native" and k == 0:
                continue
            c = hours.fair.to_numpy() + k * s_hat.to_numpy()
            res = evaluate(hours, residual, ladder_book(c, off, mw, off, mw))
            summarize(hours, res, base, f"{lad_name} k={k}")
            r2 = evaluate(hours, residual, ladder_book(c, off, mw, off, mw), feedback=2 * FEEDBACK)
            b2 = evaluate(hours, residual, native_book(hours), feedback=2 * FEEDBACK)
            print(f"   gross d {res.gross.sum()-base.gross.sum():,.0f}  fb2x d {r2.pnl.sum()-b2.pnl.sum():,.0f}  mean net {res.net.mean():.1f}")
            if k in (1.0, 2.0):
                r3 = evaluate(hours, residual, ladder_book(c, off, 3 * mw, off, 3 * mw), native_scale=3.0)
                summarize(hours, r3, base3, f"   180MW {lad_name} k={k}")
