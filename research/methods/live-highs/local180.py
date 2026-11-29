"""Local-only (no API, no curves) check of the 180 MW rounds: what other books would have filled at the
official clearing prices. Ignores our own price impact and feedback, so treat differences as approximate."""
import json, sqlite3, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from harness import LEDGER, NATIVE_OFFSETS, STATE
from harness2 import cand, L

db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
market = pd.read_sql("SELECT delivery_utc, outlook_json FROM live_market WHERE delivery_utc >= '2026-11-15'", db)
market["delivery_utc"] = pd.to_datetime(market.delivery_utc, utc=True)
outlook = pd.DataFrame([json.loads(j) for j in market.outlook_json], index=market.delivery_utc).drop(columns=["delivery_utc"], errors="ignore")
entry = json.loads((STATE / "live/ladder.json").read_text())["180"]
rows, net_by_day = [], {}
from shadow import profile_at  # noqa: E402
q = ("SELECT r.evidence, s.data FROM rounds r JOIN results s USING(round_id) WHERE s.complete=1 AND "
     "substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10) >= '2026-11-20' ORDER BY r.rowid")
for (evidence, data) in db.execute(q):
    o = pd.DataFrame(json.loads(data)["orders"]); o["delivery_utc"] = pd.to_datetime(o.delivery_utc, utc=True)
    day = o.delivery_utc.iloc[0].date()
    signed = o.filled_mw.where(o.side == "buy", -o.filled_mw)
    net = signed.groupby(o.delivery_utc).sum()
    cap = o[o.side == "buy"].groupby("delivery_utc").volume_mw.sum().max()
    net_by_day[day] = float(net.mean())
    if cap < 170:
        continue
    hrs = pd.DatetimeIndex(sorted(o.delivery_utc.unique()))
    entry = profile_at(pd.Timestamp(json.loads(evidence)["accepted_at"]), cap) or entry  # profile in force for this book
    tilt = cand.spread_tilt(outlook.reindex(hrs), entry.get("tilt"))
    prev = net_by_day.get(day - pd.Timedelta(days=1))
    lean = entry.get("net_lean_c", 0) * float(np.clip(prev / cap, -1, 1)) if prev is not None else 0.0
    best = o[o.side == "buy"].groupby("delivery_utc").price_eur_mwh.max().reindex(hrs).to_numpy()
    center = best + 4.5
    plain = center - tilt - lean
    b = entry.get("shape_b", 0.0)
    fair = (plain - b * np.nanmean(plain)) / (1 - b)
    g = o.groupby("delivery_utc").agg(da=("day_ahead_price_eur_mwh", "first"), settle=("realised_price_eur_mwh", "first")).reindex(hrs)
    active = sum(w for w, off in zip(entry["buy_weights"], entry["buy_offsets"]) if off < 100) / sum(entry["buy_weights"])
    for i, h in enumerate(hrs):
        rows.append(dict(h=h, day=day, cap=cap, active=active, k=(entry.get("tilt") or {}).get("k", 0.0), da=g.da.iloc[i], settle=g.settle.iloc[i], net=net.reindex(hrs).iloc[i], center=center[i],
                         fair=fair[i], tilt=tilt[i], lean=lean, shape=center[i] - tilt[i] - lean - fair[i]))
H = pd.DataFrame(rows).set_index("h")
H["spread"] = H.settle - H.da
print(f"{H.day.nunique()} settled 180 MW days; actual P&L {(H.net * H.spread).sum()/1e3:+,.0f}k; mean spread {H.spread.mean():+.1f}, mean |spread| {H.spread.abs().mean():.1f}")
print(f"clearing - V3 fair: mean {(H.da - H.fair).mean():+.1f}, mean abs {(H.da - H.fair).abs().mean():.1f} (60 MW era: about +8 / 11);  clearing - our center: mean {(H.da - H.center).mean():+.1f}, abs {(H.da - H.center).abs().mean():.1f}")
print(f"our net/cap: mean {(H.net / H.cap).mean():+.2f}, mean abs {(H.net.abs() / H.cap).mean():.2f}; tilt mean {H.tilt.mean():+.1f} abs {H.tilt.abs().mean():.1f}; lean mean {H.lean.mean():+.2f}")
print(f"corr(tilt, spread) {np.corrcoef(H.tilt, H.spread)[0,1]:+.3f}; E[sign(tilt)*spread] {(np.sign(H.tilt) * H.spread).mean():+.1f}; corr(clearing-fair, spread) {np.corrcoef(H.da - H.fair, H.spread)[0,1]:+.3f}")


def pnl(center, span, midday=True, native=False):
    """P&L per day of a ladder at the official clearing prices (10 equal rungs per side, cap from the round)."""
    hr = H.index.hour.to_numpy()
    off = NATIVE_OFFSETS if native else 4.5 + span * L
    x = (H.da - center).to_numpy()[:, None]
    rung = (H.cap.to_numpy() / 10)[:, None]
    buy = ((-x) > off[None, :]) * rung
    sell = (x > off[None, :]) * rung
    if midday and not native:
        outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= 18]
        m = (hr >= 10) & (hr <= 15)
        s2 = (x > outer[None, :]) * (H.cap.to_numpy() / len(outer))[:, None]
        sell = np.where(m[:, None], 0.0, sell); extra = np.where(m, s2.sum(1), 0.0)
    else:
        extra = 0.0
    net = buy.sum(1) - sell.sum(1) - extra
    return pd.Series(net * H.spread.to_numpy(), index=H.index).groupby(H.day).sum(), np.abs(net).mean() / H.cap.mean()


act = (H.net * H.spread).groupby(H.day).sum()
live_d, _ = pnl(H.center, 18.0)


def versus_live(d):
    """Paired daily difference versus the live rule: total and t-stat."""
    diff = d - live_d
    t = diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 2 and diff.std() > 0 else 0.0
    return f"vs live {diff.sum()/1e3:>+6,.0f}k t {t:+.2f} last10 {diff.iloc[-10:].sum()/1e3:>+5,.0f}k"
print("\nper day actual (last 12):", " ".join(f"{v/1e3:+.0f}" for v in act.iloc[-12:]))
for label, (d, a) in {
    "live rule (fixed-price approx)": pnl(H.center, 18.0),
    "native V3 ladder at V3 fair": pnl(H.fair, None, native=True),
    "live ladder, no tilt/lean/shape": pnl(H.fair, 18.0),
    "live center, native ladder": pnl(H.center, None, native=True),
    "live center, span 30": pnl(H.center, 30.0),
    "live center, span 45": pnl(H.center, 45.0),
    "live center, span 10": pnl(H.center, 10.0),
    "half tilt (center - tilt/2)": pnl(H.center - H.tilt / 2, 18.0),
    "no lean": pnl(H.center - H.lean, 18.0),
    "no midday rule": pnl(H.center, 18.0, midday=False),
    "center +10": pnl(H.center + 10, 18.0), "center -10": pnl(H.center - 10, 18.0),
    "double tilt": pnl(H.center + H.tilt, 18.0), "tilt reversed": pnl(H.center - 2 * H.tilt, 18.0),
    "V3 fair, span 45": pnl(H.fair, 45.0),
}.items():
    print(f"{label:34} total {d.sum()/1e3:>+7,.0f}k  |net|/cap {a:.2f}  {versus_live(d)}  last days " + " ".join(f"{v/1e3:+.0f}" for v in d.iloc[-8:]))

if __name__ == "__main__":
    print()
    H["x"] = H.da - H.fair
    for col, bins in (("x", [-99, -25, -15, -8, -3, 3, 8, 15, 25, 99]), ("tilt", [-99, -15, -8, -3, 3, 8, 15, 99])):
        g = H.groupby(pd.cut(H[col], bins)).agg(n=("spread", "size"), spread=("spread", "mean"), med=("spread", "median"), net=("net", "mean"))
        print(f"E[spread | {col}] at 180 MW:"); print(g.round(1).to_string())
    hb = pd.cut(H.index.hour, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"])
    print(H.groupby(hb).agg(spread=("spread", "mean"), x=("x", "mean"), net=("net", "mean"), tilt=("tilt", "mean"), pnl=("spread", lambda s: (H.loc[s.index, "net"] * s).sum() / 1e3)).round(1).to_string())
    d = H.groupby("day").agg(spread=("spread", "mean"), x=("x", "mean"), net=("net", "mean"), tilt=("tilt", "mean"))
    print("day-level corr: x vs spread", round(d.x.corr(d.spread), 2), "| tilt vs spread", round(d.tilt.corr(d.spread), 2), "| net vs spread", round(d.net.corr(d.spread), 2), "| within-day (demeaned) corr x vs spread",
          round(np.corrcoef(H.x - H.groupby('day').x.transform('mean'), H.spread - H.groupby('day').spread.transform('mean'))[0, 1], 2))
