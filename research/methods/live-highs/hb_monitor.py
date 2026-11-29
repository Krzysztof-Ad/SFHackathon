"""Monitor the hour-block books: daily P&L, fills versus targets and the P&L split by hour group (local ledger only).

Usage: ./run.sh hb_monitor.py [FIRST_DELIVERY_DAY]   (default: first day whose book had fewer than 100 rows at 180 MW)
"""
import json, sqlite3, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from harness import LEDGER

db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
rows = []
q = ("SELECT s.data, json_array_length(json_extract(r.payload,'$.orders')) FROM rounds r JOIN results s USING(round_id) "
     "WHERE s.complete=1 AND substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10) >= '2027-01-01' ORDER BY r.rowid")
for data, n_orders in db.execute(q):
    if n_orders >= 100:
        continue
    o = pd.DataFrame(json.loads(data)["orders"]); o["t"] = pd.to_datetime(o.delivery_utc, utc=True)
    signed = o.filled_mw.where(o.side == "buy", -o.filled_mw)
    posted = o.volume_mw.where(o.side == "buy", -o.volume_mw)[(o.price_eur_mwh - o.groupby("t").day_ahead_price_eur_mwh.transform("first")).abs() < 150]
    g = o.groupby("t").agg(da=("day_ahead_price_eur_mwh", "first"), settle=("realised_price_eur_mwh", "first"), pnl=("pnl_eur", "sum"))
    g["net"] = signed.groupby(o.t).sum(); g["target"] = posted.groupby(o.t[posted.index]).sum().reindex(g.index).fillna(0.0)
    rows.append(g)
if not rows:
    raise SystemExit("no settled hour-block day yet")
H = pd.concat(rows); H["spread"] = H.settle - H.da; day = H.index.normalize()
if len(sys.argv) > 1:
    H = H[day >= pd.Timestamp(sys.argv[1], tz="UTC")]; day = H.index.normalize()
d = H.pnl.groupby(day).sum()
t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 2 else float("nan")
print(f"{len(d)} settled hour-block days {d.index.min().date()}..{d.index.max().date()}: total {d.sum()/1e3:+,.0f}k, per day {d.mean()/1e3:+.1f}k, t {t:+.2f}, worst {d.min()/1e3:+.0f}k, positive {(d > 0).mean():.2f}")
print("per day (k):", " ".join(f"{v/1e3:+.0f}" for v in d.iloc[-30:]))
print(f"fill check: mean |net - target| {np.abs(H.net - H.target).mean():.1f} MW, unfilled hours {(H.net.abs() < 0.5 * H.target.abs()).mean():.2f}; day-mean net {H.net.groupby(day).mean().mean():+.1f} MW")
hb = pd.cut(H.index.hour, [-1, 5, 8, 15, 19, 23], labels=["00-05", "06-08", "09-15", "16-19", "20-23"])
print(H.groupby(hb).agg(net=("net", "mean"), spread=("spread", "mean"), pnl_k=("pnl", lambda s: s.sum() / 1e3)).round(1).to_string())
dev = (H.spread - H.spread.groupby(day).transform("mean")).groupby(H.index.hour).mean()
print("within-day spread deviation by hour:", " ".join(f"{v:+.0f}" for v in dev), "| corr with our positions", round(np.corrcoef(dev, H.net.groupby(H.index.hour).mean())[0, 1], 2))
