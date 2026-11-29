"""Rival depth/pressure family: price impact per MW, rival pressure persistence, crowding near clearing."""
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, summarize, clear, FEEDBACK, NATIVE_OFFSETS

hours, residual, market = load()
H = len(hours)
e = np.empty(0)
rows = []
for i, c in enumerate(residual):
    p0, _, _ = clear(c, e, e, e, e)
    r = dict(p0=p0)
    for mw in (60, 180):
        r[f"up{mw}"] = clear(c, [1e4], [mw], e, e)[0] - p0
        r[f"dn{mw}"] = p0 - clear(c, e, e, [-1e4], [mw])[0]
    prices, s, d = c
    near = (prices >= p0 - 30) & (prices <= p0 + 30)
    # elastic rival volume within +/-30 of residual clearing
    s_lo = np.interp(p0 - 30, prices, s); s_hi = np.interp(p0 + 30, prices, s)
    d_lo = np.interp(p0 - 30, prices, d); d_hi = np.interp(p0 + 30, prices, d)
    r["sup_el"] = s_hi - s_lo; r["dem_el"] = d_lo - d_hi
    rows.append(r)
R = pd.DataFrame(rows, index=hours.index)
R["x0"] = R.p0 - hours.fair
R["spread"] = hours.spread
R["hour"] = hours.index.hour
R["month"] = hours.index.strftime("%Y-%m")
pd.set_option("display.width", 200)
print("=== impact EUR/MWh (median) by month ===")
print(R.groupby("month")[["up60", "dn60", "up180", "dn180", "sup_el", "dem_el"]].median().round(1))
print("=== impact by hour group ===")
R["hg"] = pd.cut(R.hour, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"])
print(R.groupby("hg", observed=True)[["up60", "dn60", "up180", "dn180"]].agg(["median", "mean"]).round(1))
print("per-MW slope (median up180/180):", (R.up180 / 180).median().round(4), "  up60/60:", (R.up60 / 60).median().round(4))

day = hours.index.normalize()
D = R.groupby(day)[["x0", "spread", "sup_el", "dem_el"]].mean()
D["x0_lag"] = D.x0.shift(1)  # D-1 curves released before gate of D
D["sp_lag"] = D.spread.shift(1)
print("=== daily persistence ===")
print(D[["x0", "x0_lag", "spread", "sp_lag"]].corr().round(3))
print("x0 daily mean by quarter:", [round(q.mean(), 1) for q in np.array_split(D.x0, 4)])

# Rule: shift center by k * (yesterday's mean x0, clipped). Also: shift by k*x0_lag only on the side.
base = evaluate(hours, residual, native_book(hours))
base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
summarize(hours, base, None, "native")
lag = D.x0_lag.reindex(day).fillna(0).to_numpy()
# walk-forward-ish robustness: report neighbourhood of k
for k in (0.25, 0.5, 0.75, 1.0):
    shift = k * np.clip(lag, -30, 30)
    for scale, b, lab in ((1, base, ""), (3, base3, " x3")):
        book = ladder_book(hours.fair.to_numpy() + shift, NATIVE_OFFSETS, 6.0 * scale, NATIVE_OFFSETS, 6.0 * scale)
        res = evaluate(hours, residual, book, native_scale=scale)
        summarize(hours, res, b, f"shift k={k}{lab}")
        if scale == 1 and k == 0.5:
            r2 = evaluate(hours, residual, book, feedback=2 * FEEDBACK); b2 = evaluate(hours, residual, native_book(hours), feedback=2 * FEEDBACK)
            summarize(hours, r2, b2, "  k=0.5 fb2x")
R.to_pickle("/tmp/rival_R.pkl")
