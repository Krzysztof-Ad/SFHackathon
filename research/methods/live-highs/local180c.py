"""Local-only check of the candidate 180 MW profile: half tilt with a wide clip, crowd hour profile, 120 MW active."""
import warnings; warnings.filterwarnings("ignore")
import json, sqlite3
import numpy as np, pandas as pd
import local180b as C
from harness import LEDGER, STATE
from harness2 import cand
H = C.H; hr = C.hr
db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
market = pd.read_sql("SELECT delivery_utc, outlook_json FROM live_market WHERE delivery_utc >= '2026-11-20'", db)
market["delivery_utc"] = pd.to_datetime(market.delivery_utc, utc=True)
outlook = pd.DataFrame([json.loads(j) for j in market.outlook_json], index=market.delivery_utc).drop(columns=["delivery_utc"], errors="ignore")
entry = json.loads((STATE / "live/ladder.json").read_text())["180"]
raw = dict(entry["tilt"], k=1.0, clip=1e9)
days = pd.DatetimeIndex(H.index.normalize().unique())
s = pd.concat([pd.Series(cand.spread_tilt(outlook.reindex(H.index[H.index.normalize() == d]), raw), index=H.index[H.index.normalize() == d]) for d in days])
H["sraw"] = s.reindex(H.index).to_numpy()
print(f"raw forecast: mean {H.sraw.mean():+.1f} sd {H.sraw.std():.1f}; share above +20: {(H.sraw > 20).mean():.2f}; by week mean:", [round(x) for x in H.sraw.groupby(np.arange(len(H)) // 168).mean()])
print("corr(raw forecast, spread)", round(np.corrcoef(H.sraw, H.spread)[0, 1], 3), "| day-level", round(H.groupby('day').sraw.mean().corr(H.groupby('day').spread.mean()), 2),
      "| within-day", round(np.corrcoef(H.sraw - H.groupby('day').sraw.transform('mean'), H.spread - H.groupby('day').spread.transform('mean'))[0, 1], 3))
base = H.center - H.tilt
for label, k, clip, hp, cap, span in (
    ("live now (k1 c20, cap 180, span 18)", 1.0, 20, 0.0, 180.0, 18.0),
    ("k1 c20 + profile inside clip x1", 1.0, 20, 1.0, 180.0, 18.0),
    ("CANDIDATE k.5 c40 prof x2, cap 120, span 12", 0.5, 40, 2.0, 120.0, 12.0),
    ("k.5 c40 prof x2, cap 180, span 18", 0.5, 40, 2.0, 180.0, 18.0),
    ("k.5 c40 prof x2, cap 120, span 18", 0.5, 40, 2.0, 120.0, 18.0),
    ("k.25 c40 prof x4, cap 120, span 12", 0.25, 40, 4.0, 120.0, 12.0),
    ("k0 (no tilt) prof via shift, cap 120, span 12", 0.0, 40, 0.0, 120.0, 12.0),
    ("k1 c40 prof x1, cap 120, span 12", 1.0, 40, 1.0, 120.0, 12.0),
):
    center = base + k * np.clip(H.sraw + hp * C.PROFILE[hr], -clip, clip)
    if k == 0.0:
        center = base + C.PROFILE[hr]
    C.show(label, *C.pnl(center, eff_cap=cap, span=span))
