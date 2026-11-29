import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, json, sqlite3
from harness import LEDGER
from crowd_profile import W, S
db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
m = pd.read_sql("SELECT delivery_utc, day_ahead, settlement, demand_mw, wind_mw, solar_mw, thermal_available_mw, outlook_json FROM live_market WHERE realised_available=1 ORDER BY delivery_utc", db)
m["t"] = pd.to_datetime(m.delivery_utc, utc=True); m = m.set_index("t")
o = pd.DataFrame([json.loads(j) for j in m.outlook_json], index=m.index)
f = pd.DataFrame({"spread": m.settlement - m.day_ahead,
                  "eL": m.demand_mw - o[[f"load_forecaster_{i}" for i in range(1, 5)]].mean(1),
                  "eW": m.wind_mw - o[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ W,
                  "eS": m.solar_mw - o[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ S,
                  "eT": m.thermal_available_mw - o.thermal_announced_mw}).dropna()
f["eR"] = f.eL - f.eW - f.eS
f["phys"] = 0.0178 * f.eR - 0.0095 * f.eT
f["resid"] = f.spread - f.phys
f["mo"] = f.index.tz_localize(None).to_period("M").astype(str)
t = f.groupby("mo").agg(days=("spread", lambda s: len(s) / 24), spread=("spread", "mean"), eL=("eL", "mean"), eW=("eW", "mean"), eS=("eS", "mean"), eR=("eR", "mean"), eT=("eT", "mean"), phys=("phys", "mean"), resid=("resid", "mean"))
print(t.round(0).astype(int).to_string())
d = f.groupby(f.index.normalize())[["phys", "resid", "eL", "eR"]].mean()
print("daily autocorr lag1/2/7  phys:", [round(d.phys.autocorr(k), 2) for k in (1, 2, 7)], " resid:", [round(d.resid.autocorr(k), 2) for k in (1, 2, 7)], " eL:", [round(d.eL.autocorr(k), 2) for k in (1, 2, 7)])
r14 = d.rolling(14).mean()
print("corr(14-day trailing mean ending D-2, day D)  phys:", round(r14.phys.shift(2).corr(d.phys), 3), " resid:", round(r14.resid.shift(2).corr(d.resid), 3), " eL:", round(r14.eL.shift(2).corr(d.eL), 3))
new = d[d.index >= "2026-11-23"]
print("180 MW era only: corr(7-day trailing resid ending D-2, resid D):", round(new.resid.rolling(7).mean().shift(2).corr(new.resid), 3), "| resid by week:", [round(x) for x in new.resid.groupby(np.arange(len(new)) // 7).mean()], "| phys by week:", [round(x) for x in new.phys.groupby(np.arange(len(new)) // 7).mean()])
