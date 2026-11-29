"""Hour-of-day spread profile in the 180 MW phase versus the late 60 MW phase (local ledger only)."""
import json, sqlite3, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from harness import LEDGER
db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
m = pd.read_sql("SELECT delivery_utc, day_ahead, settlement FROM live_market WHERE realised_available=1 AND delivery_utc >= '2026-06-01' ORDER BY delivery_utc", db)
m["t"] = pd.to_datetime(m.delivery_utc, utc=True); m = m.set_index("t"); m["spread"] = m.settlement - m.day_ahead
new = m[m.index >= "2026-11-23"]; old = m[(m.index < "2026-11-23") & (m.index >= "2026-08-01")]
print("180 MW days:", new.index.normalize().nunique(), "mean spread", round(new.spread.mean(), 1), "| late 60 MW days:", old.index.normalize().nunique(), "mean", round(old.spread.mean(), 1))
a, b = new.spread.groupby(new.index.hour).mean(), old.spread.groupby(old.index.hour).mean()
se = new.spread.groupby(new.index.hour).std() / np.sqrt(new.spread.groupby(new.index.hour).count())
print("hour      :", " ".join(f"{h:>5d}" for h in range(24)))
print("180 MW    :", " ".join(f"{v:>+5.0f}" for v in a))
print("  s.e.    :", " ".join(f"{v:>5.0f}" for v in se))
print("late 60 MW:", " ".join(f"{v:>+5.0f}" for v in b))
print("corr of hour profiles (demeaned):", round(np.corrcoef(a - a.mean(), b - b.mean())[0, 1], 2), "| amplitude sd 180:", round(a.std(), 1), "60:", round(b.std(), 1))
d = new.spread.groupby(new.index.normalize()).mean()
print("daily mean spread, 180 MW days:", " ".join(f"{v:+.0f}" for v in d))
print("daily mean autocorr lag1:", round(d.autocorr(1), 2), " share of days > 0:", round((d > 0).mean(), 2), " t of mean:", round(d.mean() / (d.std() / np.sqrt(len(d))), 2))
d60 = old.spread.groupby(old.index.normalize()).mean()
print("late 60 MW: daily mean", round(d60.mean(), 1), "sd", round(d60.std(), 1), "| 180 MW: sd", round(d.std(), 1), "| hourly sd 180:", round(new.spread.std(), 1), "60:", round(old.spread.std(), 1))
