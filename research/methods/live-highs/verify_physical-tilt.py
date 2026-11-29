"""Skeptic re-implementation of the physical-tilt claim (forecast-only ridge S_hat, center = fair + k*S_hat)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, FEEDBACK, NATIVE_OFFSETS

hours, residual, market = load()
WW = np.array([0.665, 0.212, 0.053, 0.070]); SW = np.array([0.368, 0.070, 0.374, 0.188])


def feats(df):
    """Gate-visible features only: forecaster deviations from mix, levels, utilisation, hour dummies."""
    lf = df[[f"load_forecaster_{i}" for i in range(1, 5)]].to_numpy(float)
    wf = df[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy(float)
    sf = df[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy(float)
    L, W, S = lf.mean(1), wf @ WW, sf @ SW
    F = {}
    for i in range(4):
        F[f"dL{i}"] = lf[:, i] - L; F[f"dW{i}"] = wf[:, i] - W; F[f"dS{i}"] = sf[:, i] - S
    F["wlev"] = W / df.wind_installed_mw.to_numpy(float)
    F["slev"] = S / df.solar_installed_mw.to_numpy(float)
    F["util"] = (L - W - S) / df.thermal_announced_mw.to_numpy(float)
    X = pd.DataFrame(F, index=df.index)
    for h in range(24):
        X[f"h{h}"] = (df.index.hour == h).astype(float)
    return X.fillna(0.0)


X = feats(market)
y = (market.settlement - market.day_ahead)


def walk(lam=0.1, clip=150, lag_days=1, refit="M"):
    """Expanding ridge; for each refit period train on rows with delivery < period start - lag_days."""
    pred = pd.Series(np.nan, index=X.index)
    per = X.index.tz_convert(None).to_period(refit)
    for p in per.unique()[3 if refit == "M" else 13:]:
        start = p.start_time.tz_localize("UTC")
        tr = (X.index < start - pd.Timedelta(days=lag_days)) & y.notna().to_numpy()
        A = X[tr].to_numpy(); mu, sd = A.mean(0), A.std(0) + 1e-9
        Z = (A - mu) / sd; t = y[tr].clip(-clip, clip).to_numpy()
        b = np.linalg.solve(Z.T @ Z + lam * len(Z) * np.eye(Z.shape[1]), Z.T @ (t - t.mean()))
        te = per == p
        pred[te] = ((X[te].to_numpy() - mu) / sd) @ b + t.mean()
    return pred.reindex(hours.index)


day = hours.index.normalize()
dspread = hours.spread.groupby(day).mean()
T14 = 4.5 + 14 * np.linspace(0, 1, 10) ** 1.35
mw = hours.cap.iloc[0] / 10
B = {(sc, fb): evaluate(hours, residual, native_book(hours, sc), feedback=fb, native_scale=sc)
     for sc in (1.0, 3.0) for fb in (FEEDBACK, 2 * FEEDBACK)}


def report(s, off, k, sc, label, full=False):
    c = hours.fair.to_numpy() + k * np.nan_to_num(s.to_numpy())
    r = evaluate(hours, residual, ladder_book(c, off, sc * mw, off, sc * mw), native_scale=sc)
    base = B[(sc, FEEDBACK)]
    d = r.pnl.groupby(day).sum() - base.pnl.groupby(day).sum()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d))
    q = [x.sum() for x in np.array_split(d, 4)]; h = [x.sum() for x in np.array_split(d, 2)]
    out = dict(label=label, d=d.sum(), t=t, q=[round(v / 1e3) for v in q], h1=h[0], h2=h[1],
               last60=d.iloc[-60:].sum(), drop3=d.sum() - d.nlargest(3).sum(),
               hi=d[dspread > 30].sum(), lo=d[dspread < -30].sum(),
               gross=r.gross.sum() - base.gross.sum())
    if full:
        r2 = evaluate(hours, residual, ladder_book(c, off, sc * mw, off, sc * mw), feedback=2 * FEEDBACK, native_scale=sc)
        out["fb2"] = r2.pnl.sum() - B[(sc, 2 * FEEDBACK)].pnl.sum()
    print({k_: (round(v) if isinstance(v, float) else v) for k_, v in out.items()} | {"t": round(t, 2)}, flush=True)
    return out


if __name__ == "__main__":
    s = walk()
    print("OOS corr hourly", np.corrcoef(s, hours.spread)[0, 1].round(3),
          "daily", np.corrcoef(s.groupby(day).mean(), dspread)[0, 1].round(3), "nan", s.isna().sum())
    try:
        theirs = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index)
        print("corr with their s_hat", np.corrcoef(s, theirs)[0, 1].round(4))
    except Exception as e:
        print("no theirs", e)
    # Main claims
    for sc in (1.0, 3.0):
        report(s, T14, 1.0, sc, f"tight14 k=1 x{sc}", full=True)
        report(s, NATIVE_OFFSETS, 1.0, sc, f"native k=1 x{sc}", full=True)
        report(s, T14, 0.0, sc, f"tight14 k=0 x{sc}")
    # Neighbourhood k and predictor robustness (tight14, 60 MW)
    for k in (0.5, 1.5):
        report(s, T14, k, 1.0, f"tight14 k={k}")
    # Stricter point-in-time: lag 2 days, and lambda neighbours, weekly refit
    report(walk(lag_days=2), T14, 1.0, 1.0, "lag2")
    report(walk(lam=0.01), T14, 1.0, 1.0, "lam0.01")
    report(walk(lam=1.0), T14, 1.0, 1.0, "lam1.0")
    report(walk(refit="W"), T14, 1.0, 1.0, "weekly refit")
    # Placebo: shuffle S_hat across days (keeps hour pattern? no) -> expect ~tight14 k=0
    rng = np.random.default_rng(0)
    perm = s.groupby(day).mean(); pd_ = pd.Series(rng.permutation(perm.to_numpy()), index=perm.index)
    sp = s - perm.reindex(day).to_numpy() + pd_.reindex(day).to_numpy()
    report(sp, T14, 1.0, 1.0, "placebo day-shuffle")
