"""Two-part spread forecast for the 180 MW phase: stable physics plus a fast crowd-response model.

spread = phys + resid, phys = 0.0178 * realised residual-load error - 0.0095 * thermal gap.
  * E[phys | gate features]: ridge on every released live hour (physics does not depend on the MW cap).
  * E[resid | forecast components]: OLS on 180 MW-era hours only. Rivals trade the same public signals,
    and their aggregate position moves settlement the other way, so resid loads negatively on them.
Walk-forward: for day D both parts use only hours of days <= D-2. Local data only (no API).
Usage: ./run.sh crowd_model.py            -> walk-forward check
       ./run.sh crowd_model.py coef       -> also write crowd_coef.csv (deployment coefficients, s_hat_coef layout)
"""
import warnings; warnings.filterwarnings("ignore")
import json, sqlite3, sys
import numpy as np, pandas as pd
from harness import LEDGER
from crowd_profile import residual_frame, W, S

START_180 = pd.Timestamp("2026-11-23", tz="UTC")
GROUPS = {"wind_dis": [f"dW{i}" for i in range(4)], "solar_dis": [f"dS{i}" for i in range(4)], "load_dis": [f"dL{i}" for i in range(4)],
          "levels": ["wlev", "slev", "util"], "hours": [f"h{h}" for h in range(24)]}


def features():
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    m = pd.read_sql("SELECT delivery_utc, outlook_json FROM live_market ORDER BY delivery_utc", db)
    idx = pd.DatetimeIndex(pd.to_datetime(m.delivery_utc, utc=True))
    o = pd.DataFrame([json.loads(j) for j in m.outlook_json], index=idx)
    lf = o[[f"load_forecaster_{i}" for i in range(1, 5)]].to_numpy(float); wf = o[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy(float)
    sf = o[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy(float)
    Lm, Wm, Sm = lf.mean(1), wf @ W, sf @ S
    X = pd.DataFrame(index=idx)
    for i in range(4):
        X[f"dL{i}"] = lf[:, i] - Lm; X[f"dW{i}"] = wf[:, i] - Wm; X[f"dS{i}"] = sf[:, i] - Sm
    X["wlev"] = Wm / o.wind_installed_mw.to_numpy(); X["slev"] = Sm / o.solar_installed_mw.to_numpy(); X["util"] = (Lm - Wm - Sm) / o.thermal_announced_mw.to_numpy()
    for h in range(24):
        X[f"h{h}"] = (idx.hour == h).astype(float)
    return X.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def ridge(A, y, alpha=100.0):
    mu, sd = A.mean(0), A.std(0) + 1e-9
    Z = (A - mu) / sd
    beta = np.linalg.solve(Z.T @ Z + alpha * len(Z) / 1000 * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return mu, sd, beta, y.mean()


X = features()
R = residual_frame()
old = pd.read_csv("s_hat_coef.csv", index_col=0)
cols = list(old.index)
comp_all = (X[cols] - old.mu) / old.sd * old.beta                      # contribution of each feature in the old spread model
C = pd.DataFrame({g: comp_all[f].sum(1) for g, f in GROUPS.items()}, index=X.index)
D = R.join(X, how="inner").join(C, how="inner", rsuffix="_c")
days = pd.DatetimeIndex(D.index.normalize().unique())
new_days = days[days >= START_180]


def fit(cut, with_intercept=True, crowd_days=None):
    """Return (phys ridge, crowd OLS coefficients over GROUPS [+ intercept]) from hours before `cut`."""
    tr = D[D.index < cut]
    pm = ridge(tr[cols].to_numpy(), tr.phys.clip(-150, 150).to_numpy())
    cr = tr[tr.index >= START_180]
    if crowd_days:
        cr = cr[cr.index >= cut - pd.Timedelta(days=crowd_days)]
    A = cr[list(GROUPS)].to_numpy()
    A = np.c_[A, np.ones(len(A))] if with_intercept else A - A.mean(0)
    y = cr.resid.clip(-120, 120).to_numpy()
    g, *_ = np.linalg.lstsq(A, y if with_intercept else y - y.mean(), rcond=None)
    return pm, (np.r_[g, 0.0] if not with_intercept else g)


def predict(pm, g, rows):
    mu, sd, beta, ym = pm
    phys_hat = ((rows[cols].to_numpy() - mu) / sd) @ beta + ym
    crowd_hat = rows[list(GROUPS)].to_numpy() @ g[:-1] + g[-1]
    return phys_hat, crowd_hat


if __name__ == "__main__":
    out = []
    for variant, kw in (("crowd with intercept", dict(with_intercept=True)), ("crowd without level", dict(with_intercept=False)), ("crowd, last 30 days, no level", dict(with_intercept=False, crowd_days=30))):
        preds = []
        for d in new_days[20:]:
            pm, g = fit(d - pd.Timedelta(days=1), **kw)        # hours of days <= D-2
            rows = D[D.index.normalize() == d]
            ph, ch = predict(pm, g, rows)
            preds.append(pd.DataFrame({"phys_hat": ph, "crowd_hat": ch, "s": ph + ch, "spread": rows.spread, "phys": rows.phys, "resid": rows.resid,
                                       "old": rows[list(GROUPS)].sum(1) + old.intercept.iloc[0]}, index=rows.index))
        P = pd.concat(preds); dm = P.groupby(P.index.normalize()).mean()
        c = lambda a, b: np.corrcoef(a, b)[0, 1]  # noqa: E731
        print(f"{variant}: {dm.shape[0]} walk-forward days | corr(s, spread) hourly {c(P.s, P.spread):+.3f} daily {c(dm.s, dm.spread):+.2f} E[sign(s)*spread] {(np.sign(P.s) * P.spread).mean():+.1f}"
              f" | phys_hat vs phys {c(P.phys_hat, P.phys):+.3f} | crowd_hat vs resid {c(P.crowd_hat, P.resid):+.3f} | old forecast vs spread {c(P.old, P.spread):+.3f}"
              f" | s sd {P.s.std():.1f} mean {P.s.mean():+.1f}; halves corr {c(P.s[:len(P)//2], P.spread[:len(P)//2]):+.3f} / {c(P.s[len(P)//2:], P.spread[len(P)//2:]):+.3f}; last crowd coef {np.round(g, 2)}")
        out.append(P)
    out[1].to_pickle("crowd_wf.pkl")
    if "coef" in sys.argv:
        pm, g = fit(D.index.max() + pd.Timedelta(hours=1), with_intercept=False)
        mu, sd, beta, ym = pm
        coef = pd.DataFrame({"mu": mu, "sd": sd, "beta": beta}, index=cols)
        # Crowd part is linear in the old model's per-feature contributions: add g_group * old_beta * sd_new / sd_old, intercept keeps the means.
        intercept = ym
        for (grp, feats), gg in zip(GROUPS.items(), g[:-1]):
            for f in feats:
                coef.loc[f, "beta"] += gg * old.beta[f] * coef.sd[f] / old.sd[f]
                intercept += gg * old.beta[f] * (coef.mu[f] - old.mu[f]) / old.sd[f]
        tr180 = D[D.index >= START_180]
        intercept -= float((tr180[list(GROUPS)].to_numpy() @ g[:-1]).mean())       # crowd part centred on the 180 MW era
        coef["intercept"] = intercept
        coef.to_csv("crowd_coef.csv")
        chk = ((X[cols] - coef.mu) / coef.sd * coef.beta).sum(1) + intercept
        ph, ch = predict(pm, g, tr180); ch = ch - ch.mean()
        print("deployment coefficient check, max abs diff vs direct:", float(np.abs(chk.reindex(tr180.index).to_numpy() - (ph + ch)).max()), "| crowd slopes", dict(zip(GROUPS, np.round(g[:-1], 2))))
