"""Offline edge cases for the live/v3-highs ladder profile path (no API)."""
import importlib.util, json, math, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np, pandas as pd
spec = importlib.util.spec_from_file_location("wt_strategy", Path.home()/".local/state/sfhackathon/research/live-highs/worktree/src/strategy.py")
S = importlib.util.module_from_spec(spec); sys.modules["wt_strategy"] = S; spec.loader.exec_module(S)
PROF = Path("/tmp/review-ladder.json")
day = datetime(2026, 11, 30, tzinfo=timezone.utc)
def brief(cap=180.0, rows=10, floor=-500.0, ceil=4000.0, ts=False, n=24):
    prods = [day + timedelta(hours=h) for h in range(n)]
    if ts: prods = [pd.Timestamp(p) for p in prods]
    return {"products": prods, "order_constraints": {"max_buy_mw_per_product": cap, "max_sell_mw_per_product": cap,
            "max_orders_per_side_per_product": rows, "price_floor_eur_mwh": floor, "price_cap_eur_mwh": ceil}}
def outlook(b, nan=None, drop=None):
    rng = np.random.default_rng(0); idx = pd.DatetimeIndex(b["products"])
    df = pd.DataFrame(index=idx)
    for t, base in (("load", 9000), ("wind", 2000), ("solar", 1500)):
        for i in range(1, 5): df[f"{t}_forecaster_{i}"] = base + rng.normal(0, 300, len(idx))
    df["wind_installed_mw"] = 8000.0; df["solar_installed_mw"] = 9000.0; df["thermal_announced_mw"] = 12000.0
    if nan: df.loc[df.index[:5], nan] = np.nan
    if drop: df = df.drop(columns=drop)
    return df
def check(tag, b, orders, fair):
    c = b["order_constraints"]; ok = True
    for p in b["products"]:
        for side in ("buy", "sell"):
            rows = [o for o in orders if o.delivery_utc == p and o.side == side]
            mw = sum(o.volume_mw for o in rows)
            if len(rows) > c["max_orders_per_side_per_product"] or mw > c[f"max_{side}_mw_per_product"] + 1e-9: ok = False; print("  CAP/ROW VIOL", tag, p, side, len(rows), mw)
            if any(not math.isfinite(o.price_eur_mwh) for o in rows): ok = False; print("  NONFINITE", tag)
        bmax = max([o.price_eur_mwh for o in orders if o.delivery_utc == p and o.side == "buy"], default=-1e9)
        smin = min([o.price_eur_mwh for o in orders if o.delivery_utc == p and o.side == "sell"], default=1e9)
        if bmax >= smin: ok = False; print("  CROSS", tag, p, bmax, smin)
    tot = {s: sum(o.volume_mw for o in orders if o.side == s) for s in ("buy", "sell")}
    print(f"{tag:42s} ok={ok} n={len(orders)} buyMW={tot['buy']:.3f} sellMW={tot['sell']:.3f}")
fair = np.linspace(40, 140, 24)
for cap in (20, 60, 180, 180.0005, 179.6, 59.5):
    b = brief(cap); prof = S.load_ladder_profile(b["order_constraints"], PROF)
    print("cap", cap, "profile", None if prof is None else "loaded")
    if prof:
        ts = S.spread_tilt(outlook(b), prof["tilt"]); print("   tilt range", ts.min().round(3), ts.max().round(3))
        o = S.build_ladder_orders(b, fair, profile=prof, tilt_shift=ts); check(f"cap{cap}", b, o, fair)
b = brief(); prof = S.load_ladder_profile(b["order_constraints"], PROF)
for rows in (1, 5, 9, 10, 12):
    print("rows", rows, "profile", S.load_ladder_profile(brief(rows=rows)["order_constraints"], PROF) is not None)
o_ts = S.build_ladder_orders(brief(ts=True), fair, profile=prof, tilt_shift=S.spread_tilt(outlook(brief(ts=True)), prof["tilt"]))
o_dt = S.build_ladder_orders(b, fair, profile=prof, tilt_shift=S.spread_tilt(outlook(b), prof["tilt"]))
print("Timestamp vs datetime identical:", [(o.side, o.price_eur_mwh, o.volume_mw) for o in o_ts] == [(o.side, o.price_eur_mwh, o.volume_mw) for o in o_dt])
mid = [o for o in o_dt if o.side == "sell" and o.delivery_utc.hour == 12]; print("12UTC sell rungs", len(mid), [round(o.price_eur_mwh - fair[12], 2) for o in mid][:5])
# Non-UTC aware products (CET) -> hour must still be UTC
cet = timezone(timedelta(hours=1)); bc = brief(); bc["products"] = [p.astimezone(cet) for p in bc["products"]]
oc = S.build_ladder_orders(bc, fair, profile=prof, tilt_shift=np.zeros(24))
print("CET-aware products 11:00 UTC sell rows:", sum(1 for o in oc if o.side == "sell" and o.delivery_utc == bc["products"][11]))
# Naive datetimes
bn = brief(); bn["products"] = [p.replace(tzinfo=None) for p in bn["products"]]
try: S.build_ladder_orders(bn, fair, profile=prof, tilt_shift=np.zeros(24)); print("naive ok")
except Exception as e: print("naive raises", type(e).__name__, "(caught by plan_orders -> native)")
# NaN fair
f2 = fair.copy(); f2[[0, 5]] = np.nan; check("NaN fair", b, S.build_ladder_orders(b, f2, profile=prof, tilt_shift=np.zeros(24)), f2)
for tag, kw in (("NaN wind_forecaster_2", {"nan": "wind_forecaster_2"}), ("missing thermal col", {"drop": ["thermal_announced_mw"]}),
                ("NaN installed", {"nan": "wind_installed_mw"})):
    ts = S.spread_tilt(outlook(b, **kw), prof["tilt"]); print(f"{tag:30s} tilt finite={np.isfinite(ts).all()} first5={ts[:5].round(2)} max|.|={abs(ts).max():.2f}")
ol = outlook(b); ol["wind_installed_mw"] = 0.0; print("installed=0 tilt", S.spread_tilt(ol, prof["tilt"])[:3].round(2))
# tilt length mismatch
try: S.build_ladder_orders(b, fair, profile=prof, tilt_shift=np.zeros(23))
except Exception as e: print("tilt len mismatch raises", type(e).__name__)
# price floor near the ladder
bf = brief(floor=30.0, ceil=60.0); check("floor30/cap60 tight bounds", bf, S.build_ladder_orders(bf, fair, profile=prof, tilt_shift=np.zeros(24)), fair)
# _split_weighted_mw
for cap, w in ((180, [1]*10), (0.0005, [1]*10), (0.003, [1]*10), (60, [0, 0, 1, 0]), (59.999, [1, 2, 3]), (180.0005, [0.1]*10), (1e-9, [1])):
    v = S._split_weighted_mw(cap, np.array(w, float)); print("split", cap, w[:4], "sum", round(sum(v), 6), "min", min(v), "neg", any(x < 0 for x in v))
# Malformed profiles
def try_prof(tag, obj, raw=None):
    p = Path("/tmp/rv/p.json"); p.write_text(raw if raw is not None else json.dumps(obj))
    try: r = S.load_ladder_profile(brief()["order_constraints"], p); print(f"{tag:34s} ->", "None" if r is None else "LOADED")
    except Exception as e: print(f"{tag:34s} -> RAISES {type(e).__name__}: {e}")
good = json.loads(PROF.read_text())
try_prof("partial file", None, raw=PROF.read_text()[:500])
try_prof("empty", None, raw="")
try_prof("list root", [1])
g = json.loads(json.dumps(good)); g["180"]["hour_overrides"][0]["hours"] = [1e400]; try_prof("hours inf (1e400)", None, raw=json.dumps(g).replace("1e+400", "1e400").replace("Infinity", "1e400"))
g = json.loads(json.dumps(good)); g["180"]["hour_overrides"][0]["hours"] = "1015"; try_prof("hours as string '1015'", g)
g = json.loads(json.dumps(good)); g["180"]["sell_offsets"][0] = 1e-7; try_prof("tiny offset 1e-7", g)
g = json.loads(json.dumps(good)); g["180"]["tilt"]["features"]["nope"] = [0, 1, 1]; try_prof("unknown tilt feature", g)
r = S.load_ladder_profile(brief()["order_constraints"], Path("/tmp/rv/p.json"))
print("   unknown feature -> spread_tilt", S.spread_tilt(outlook(b), r["tilt"])[:2] if r else None)
g = json.loads(json.dumps(good)); g["180"]["sell_offsets"][0] = 1e-7
p = Path("/tmp/rv/p.json"); p.write_text(json.dumps(g)); r = S.load_ladder_profile(brief()["order_constraints"], p)
check("tiny offset book", b, S.build_ladder_orders(b, fair, profile=r, tilt_shift=np.zeros(24)), fair)
import timeit; print("load+tilt latency ms", 1000 * timeit.timeit(lambda: S.spread_tilt(outlook(b), S.load_ladder_profile(b["order_constraints"], PROF)["tilt"]), number=50) / 50)
