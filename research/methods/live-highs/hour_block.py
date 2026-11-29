"""Per-hour-of-day signal positions for the 180 MW phase: fade the stale hour pattern the crowd still trades.

target MW for UTC hour h = clip(C * g * (old hour-dummy contribution of h, demeaned over the day), +-CAP).
g is the slope of the non-physical spread residual on that contribution over 180 MW-era hours (about -1.4).
Usage: ./run.sh hour_block.py [C] [CAP]   prints the targets and their local fixed-price P&L (g fitted on all days).
"""
import warnings; warnings.filterwarnings("ignore")
import sys
import numpy as np, pandas as pd
import crowd_model as M

FB = 0.0179


def hour_signal():
    """Return (24 values of g * demeaned old hour contribution in EUR/MWh, g) from all 180 MW-era hours."""
    old = M.old
    contrib = np.array([sum(old.beta[f"h{j}"] * ((1.0 if j == h else 0.0) - old.mu[f"h{j}"]) / old.sd[f"h{j}"] for j in range(24)) for h in range(24)])
    contrib = contrib - contrib.mean()
    cr = M.D[M.D.index >= M.START_180]
    A = cr[list(M.GROUPS)].to_numpy(); A = A - A.mean(0)
    y = cr.resid.clip(-120, 120).to_numpy()
    g, *_ = np.linalg.lstsq(A, y - y.mean(), rcond=None)
    return g[list(M.GROUPS).index("hours")] * contrib, g[list(M.GROUPS).index("hours")], cr


def targets(c, cap):
    s, g, _ = hour_signal()
    return np.clip(c * s, -cap, cap), s, g


if __name__ == "__main__":
    c = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    cap = float(sys.argv[2]) if len(sys.argv) > 2 else 150.0
    n, s, g = targets(c, cap)
    _, _, cr = hour_signal()
    print(f"g = {g:+.2f} on {cr.index.normalize().nunique()} days; signal by hour (EUR):", " ".join(f"{v:+.0f}" for v in s))
    print(f"target MW by hour (c={c:g}, cap {cap:g}):", " ".join(f"{v:+.0f}" for v in n), "| sum", round(n.sum()), "| mean abs", round(np.abs(n).mean()))
    act = cr.spread.groupby(cr.index.hour).mean(); dm = (cr.spread - cr.spread.groupby(cr.index.normalize()).transform("mean")).groupby(cr.index.hour).mean()
    print("180-era mean within-day spread deviation by hour:", " ".join(f"{v:+.0f}" for v in dm), "| corr with signal", round(np.corrcoef(dm, s)[0, 1], 2))
    net = n[cr.index.hour]
    pnl = pd.Series(net * (cr.spread.to_numpy() - FB * net), index=cr.index).groupby(cr.index.normalize()).sum()
    wk = pnl.groupby(np.arange(len(pnl)) // 7).sum()
    print(f"local P&L of holding these targets on all {len(pnl)} days (own feedback charged in full): total {pnl.sum()/1e3:+,.0f}k, per day {pnl.mean()/1e3:+.1f}k, t {pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl))):+.2f}, "
          f"worst {pnl.min()/1e3:+.0f}k, positive days {(pnl > 0).mean():.2f}; by week " + " ".join(f"{v/1e3:+.0f}" for v in wk))


def blended_targets(c, cap, weight_empirical=0.5, halflife_days=30.0):
    """Targets from the average of the crowd-fade signal and the observed 180 MW-era within-day profile.

    The observed profile weights each day by 0.5 ** (age / halflife_days), so it follows seasonal drift."""
    s, g, cr = hour_signal()
    day = cr.index.normalize()
    dev = cr.spread - cr.spread.groupby(day).transform("mean")
    age = (day.max() - day).days.to_numpy()
    wgt = 0.5 ** (age / halflife_days)
    emp = np.array([np.average(dev[cr.index.hour == h], weights=wgt[cr.index.hour == h]) for h in range(24)])
    blend = (1 - weight_empirical) * s + weight_empirical * emp
    blend = blend - blend.mean()
    return np.clip(c * blend, -cap, cap), blend, cr


def profile_entry(c, cap, side_cap=180.0, weight_empirical=0.5, shift=40.2):
    """Return a ladder-profile entry that holds the targets with one marketable rung per hour; the rest is parked."""
    n, blend, cr = blended_targets(c, cap, weight_empirical)
    park = 400.0
    entry = {"buy_offsets": [park], "buy_weights": [1.0], "sell_offsets": [park], "sell_weights": [1.0],
             "center_shift": 0.0, "shape_b": 0.0, "net_lean_c": 0.0, "hour_overrides": [],
             "tilt": {"k": 3.0, "clip": shift / 3.0, "intercept": 0.0, "features": {}},
             "note": {"kind": "hour_block", "c": c, "cap": cap, "days": int(cr.index.normalize().nunique()),
                      "targets_mw": [round(float(v), 1) for v in n]}}
    for h in range(24):
        mw = float(abs(n[h]))
        entry["tilt"]["features"][f"h{h}"] = [0.0, 1.0, 0.0 if mw < 1.0 else float(np.sign(n[h])) * 100.0]
        if mw < 1.0:
            continue
        side = "buy" if n[h] > 0 else "sell"
        share = min(1.0, mw / side_cap)
        entry["hour_overrides"].append({"hours": [h], f"{side}_offsets": [1.0, park], f"{side}_weights": [share, 1.0 - share]})
    return entry


if __name__ == "__main__" and "entry" in sys.argv:
    import json
    n, blend, cr = blended_targets(c, cap)
    print("blended profile (EUR):", " ".join(f"{v:+.0f}" for v in blend)); print("targets MW:", " ".join(f"{v:+.0f}" for v in n))
    net = n[cr.index.hour]; pnl = pd.Series(net * (cr.spread.to_numpy() - FB * net), index=cr.index).groupby(cr.index.normalize()).sum()
    print(f"in-sample local P&L: total {pnl.sum()/1e3:+,.0f}k per day {pnl.mean()/1e3:+.1f}k t {pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl))):+.2f} worst {pnl.min()/1e3:+.0f}k; last 14 days {pnl.iloc[-14:].sum()/1e3:+.0f}k")
    json.dump(profile_entry(c, cap), open("/tmp/hour_block_entry.json", "w"))
