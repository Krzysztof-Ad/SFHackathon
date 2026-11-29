"""Which parts of the spread forecast still work at 180 MW? Correlate each component with the spread and
with its physical part (0.0178 * realised residual-load error - 0.0095 * thermal gap). Local data only."""
import warnings; warnings.filterwarnings("ignore")
import json, sqlite3
import numpy as np, pandas as pd
from harness import LEDGER, STATE
from crowd_profile import residual_frame, W, S

coef = pd.read_csv("s_hat_coef.csv", index_col=0)
db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
m = pd.read_sql("SELECT delivery_utc, outlook_json FROM live_market WHERE delivery_utc >= '2025-08-01' ORDER BY delivery_utc", db)
idx = pd.DatetimeIndex(pd.to_datetime(m.delivery_utc, utc=True))
o = pd.DataFrame([json.loads(j) for j in m.outlook_json], index=idx)
lf = o[[f"load_forecaster_{i}" for i in range(1, 5)]].to_numpy(float); wf = o[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy(float); sf = o[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy(float)
Lm, Wm, Sm = lf.mean(1), wf @ W, sf @ S
X = pd.DataFrame(index=idx)
for i in range(4):
    X[f"dL{i}"] = lf[:, i] - Lm; X[f"dW{i}"] = wf[:, i] - Wm; X[f"dS{i}"] = sf[:, i] - Sm
X["wlev"] = Wm / o.wind_installed_mw.to_numpy(); X["slev"] = Sm / o.solar_installed_mw.to_numpy(); X["util"] = (Lm - Wm - Sm) / o.thermal_announced_mw.to_numpy()
for h in range(24):
    X[f"h{h}"] = (idx.hour == h).astype(float)
X = X.fillna(0.0)
Z = (X[coef.index] - coef.mu) / coef.sd * coef.beta
parts = pd.DataFrame({"load_dis": Z[[f"dL{i}" for i in range(4)]].sum(1), "wind_dis": Z[[f"dW{i}" for i in range(4)]].sum(1), "solar_dis": Z[[f"dS{i}" for i in range(4)]].sum(1),
                      "levels": Z[["wlev", "slev", "util"]].sum(1), "hours": Z[[f"h{h}" for h in range(24)]].sum(1)})
parts["disagreement"] = parts.load_dis + parts.wind_dis + parts.solar_dis
parts["total"] = parts[["disagreement", "levels", "hours"]].sum(1)
R = residual_frame().join(parts, how="inner")
for name, sub in (("60 MW era (Aug 2025 - Nov 22, 2026)", R[R.index < "2026-11-23"]), ("180 MW era", R[R.index >= "2026-11-23"]), ("180 MW last 30 days", R[R.index >= R.index.max() - pd.Timedelta(days=30)])):
    day = sub.index.normalize()
    print(f"{name}: {day.nunique()} days")
    for c in ("disagreement", "wind_dis", "solar_dis", "load_dis", "levels", "hours", "total"):
        dm = sub.groupby(day)[[c, "spread", "phys"]].mean()
        print(f"   {c:13} sd {sub[c].std():5.1f} | hourly corr with spread {np.corrcoef(sub[c], sub.spread)[0,1]:+.3f} phys {np.corrcoef(sub[c], sub.phys)[0,1]:+.3f} resid {np.corrcoef(sub[c], sub.resid)[0,1]:+.3f}"
              f" | day-mean corr with spread {dm[c].corr(dm.spread):+.2f} phys {dm[c].corr(dm.phys):+.2f} | E[sign*spread] {(np.sign(sub[c] - sub[c].mean()) * sub.spread).mean():+.1f}")
