"""Conditional EV of fills: gate-visible features and E[spread | x-bin, z] tables (family: conditional EV)."""
import numpy as np, pandas as pd
from harness import load
W = np.array([0.665, 0.212, 0.053, 0.070]); S = np.array([0.368, 0.070, 0.374, 0.188])

def features(hours, market):
    h = hours.copy()
    day = h.index.normalize(); h["day"] = day
    h["hod"] = h.index.hour
    h["x"] = h.da - h.fair  # outcome (clearing) - only used as bin label / lag
    load_f = h[[f"load_forecaster_{i}" for i in range(1, 5)]].mean(1)
    wind_f = h[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ W
    sol_f = h[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ S
    h["resid_f"] = load_f - wind_f - sol_f
    h["util"] = h.resid_f / h.thermal_announced_mw
    h["solar_f"] = sol_f; h["wind_f"] = wind_f
    h["disagree"] = h[[f"wind_forecaster_{i}" for i in range(1, 5)]].std(1) + h[[f"solar_forecaster_{i}" for i in range(1, 5)]].std(1)
    h["weekend"] = h.index.dayofweek >= 5
    # PIT lags from the full market frame: D-1 da known for all hours, D-1 settle only 00..11, D-2 fully.
    m = market.copy(); m["sp"] = m.settlement - m.day_ahead; md = m.index.normalize()
    dsp = m.sp.groupby(md).mean()                       # full-day mean spread by day
    morn = m.sp[m.index.hour < 12].groupby(md[m.index.hour < 12]).mean()
    fx = h.groupby("day").x.mean()                      # daily mean x (needs D-1 da and D-1 fair)
    D = pd.Series(sorted(set(day)))
    lag = pd.DataFrame(index=D)
    lag["x_y"] = [fx.get(d - pd.Timedelta(days=1), np.nan) for d in D]
    lag["morn_y"] = [morn.get(d - pd.Timedelta(days=1), np.nan) for d in D]
    lag["sp3"] = [dsp[(dsp.index <= d - pd.Timedelta(days=2)) & (dsp.index > d - pd.Timedelta(days=5))].mean() for d in D]
    lag["sp7"] = [dsp[(dsp.index <= d - pd.Timedelta(days=2)) & (dsp.index > d - pd.Timedelta(days=9))].mean() for d in D]
    h = h.join(lag, on="day")
    return h

XB = [-1e9, -18, -4.5, 4.5, 18, 1e9]
XL = ["<-18", "-18..-4.5", "inner", "4.5..18", ">18"]

if __name__ == "__main__":
    hours, residual, market = load()
    h = features(hours, market)
    h["xb"] = pd.cut(h.x, XB, labels=XL)
    days = np.array(sorted(h.day.unique())); half = h.day >= days[len(days) // 2]
    h["half"] = np.where(half, "H2", "H1")
    conds = {
        "hodg": pd.cut(h.hod, [-1, 5, 9, 15, 19, 23], labels=["night", "am", "mid", "pm", "eve"]),
        "weekend": h.weekend,
        "fairq": pd.qcut(h.fair, 3, labels=["lo", "mid", "hi"]),
        "residq": pd.qcut(h.resid_f, 3, labels=["lo", "mid", "hi"]),
        "utilq": pd.qcut(h.util, 3, labels=["lo", "mid", "hi"]),
        "solarq": pd.qcut(h.solar_f.rank(method="first"), 3, labels=["lo", "mid", "hi"]),
        "disq": pd.qcut(h.disagree, 3, labels=["lo", "mid", "hi"]),
        "x_y": pd.cut(h.x_y, [-1e9, -5, 5, 1e9], labels=["neg", "0", "pos"]),
        "morn_y": pd.cut(h.morn_y, [-1e9, -10, 10, 1e9], labels=["neg", "0", "pos"]),
        "sp3": pd.cut(h.sp3, [-1e9, -10, 10, 1e9], labels=["neg", "0", "pos"]),
        "sp7": pd.cut(h.sp7, [-1e9, -10, 10, 1e9], labels=["neg", "0", "pos"]),
    }
    pd.set_option("display.width", 250)
    for k, c in conds.items():
        t = h.groupby([c.rename(k), "xb", "half"], observed=True).spread.agg(["mean", "count"]).unstack("half")
        t = t["mean"].round(1).astype(str) + " (" + t["count"].astype("Int64").astype(str) + ")"
        print(f"\n== {k}"); print(t.unstack("xb").to_string() if False else t.to_string())
