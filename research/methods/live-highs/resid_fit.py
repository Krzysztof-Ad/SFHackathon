import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, json, sqlite3
from harness import LEDGER
from crowd_profile import W, S
db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
m = pd.read_sql("SELECT delivery_utc, day_ahead, settlement, demand_mw, wind_mw, solar_mw, thermal_available_mw, outlook_json FROM live_market WHERE realised_available=1 AND delivery_utc>='2026-08-01' ORDER BY delivery_utc", db)
m["t"] = pd.to_datetime(m.delivery_utc, utc=True); m = m.set_index("t")
o = pd.DataFrame([json.loads(j) for j in m.outlook_json], index=m.index)
L = o[[f"load_forecaster_{i}" for i in range(1, 5)]].mean(1); Wf = o[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ W; Sf = o[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ S
f = pd.DataFrame({"spread": m.settlement - m.day_ahead, "eL": m.demand_mw - L, "eW": m.wind_mw - Wf, "eS": m.solar_mw - Sf, "eT": m.thermal_available_mw - o.thermal_announced_mw, "da": m.day_ahead}).dropna()
f["eR"] = f.eL - f.eW - f.eS
for name, s in (("late 60 MW (Aug 1 - Nov 22)", f[f.index < "2026-11-23"]), ("180 MW (from Nov 23)", f[f.index >= "2026-11-23"])):
    X = np.c_[s.eR, s.eT, np.ones(len(s))]; b, *_ = np.linalg.lstsq(X, s.spread, rcond=None); r = s.spread - X @ b
    X2 = np.c_[s.eL, -s.eW, -s.eS, s.eT, np.ones(len(s))]; b2, *_ = np.linalg.lstsq(X2, s.spread, rcond=None)
    print(f"{name}: n {len(s)} | slope eR {b[0]:.4f} eT {b[1]:.4f} intercept {b[2]:+.1f} R2 {1 - r.var() / s.spread.var():.3f} | separate slopes load {b2[0]:.4f} wind {b2[1]:.4f} solar {b2[2]:.4f} intercept {b2[4]:+.1f}"
          f" | means: spread {s.spread.mean():+.1f} eR {s.eR.mean():+.0f} MW (eL {s.eL.mean():+.0f}, eW {s.eW.mean():+.0f}, eS {s.eS.mean():+.0f}) eT {s.eT.mean():+.0f} | DA mean {s.da.mean():.0f}")
    pos = s[s.eR > 0]; neg = s[s.eR <= 0]
    for nm, q in (("eR>0", pos), ("eR<=0", neg)):
        Xq = np.c_[q.eR, np.ones(len(q))]; bq, *_ = np.linalg.lstsq(Xq, q.spread, rcond=None); print(f"     {nm}: n {len(q)} slope {bq[0]:.4f} intercept {bq[1]:+.1f}")
