"""One-call testing of small book ideas against the CURRENT LIVE rule on 349 days of exact re-clearing.

    from quick import G, live_book, make_book, grade
    def my_book(scale):                       # scale 1.0 = 60 MW, 3.0 = 180 MW proxy
        bid, bv, ask, sv = live_book(scale)   # arrays (hours, 10): buy limits, buy MW, sell limits, sell MW
        ...change them using columns of G only...
        return bid, bv, ask, sv
    grade("my idea", my_book)

G holds only gate-visible inputs (one row per delivery hour, same order as the book arrays). Outcomes
(clearing, settlement, fills) are hidden inside grade(). Each side may use at most 10 rungs with MW > 0 and
at most cap*scale MW per hour (grade checks this). Run scripts with ./run.sh yourscript.py.
"""
import json
import pickle
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from harness import FEEDBACK, NATIVE_OFFSETS, WORK, clear, evaluate  # noqa: E402
from harness2 import L, deployed_s_hat, load2, rule_book  # noqa: E402

_hours, _residual = load2()
_day = _hours.index.normalize()
_REC = pd.Timestamp("2026-05-26", tz="UTC")
LIVE = {1.0: dict(k=1.0, clip=20.0, span=14.0), 3.0: dict(k=1.0, clip=20.0, span=18.0)}
RESULTS = WORK / "ideas_results.jsonl"


def _forecasts():
    wf = pd.read_parquet("s_hat.parquet").s_hat.reindex(_hours.index)
    hourly = np.where(wf.notna(), wf, deployed_s_hat(_hours))
    p2 = pd.read_parquet("pred2_s_hat.parquet").s_hat.reindex(_hours.index)
    day_level = np.where(p2.notna(), p2, hourly)
    return hourly, hourly + 0.5 * (day_level - hourly)


def _gate_frame():
    h = _hours
    g = pd.DataFrame(index=h.index)
    g["fair"], g["cap"] = h.fair, h.cap
    g["hour"], g["dow"], g["month"] = h.index.hour, h.index.dayofweek, h.index.month
    for c in h.columns:
        if "forecaster" in c or "installed" in c or c == "thermal_announced_mw":
            g[c] = h[c]
    lf = h[[f"load_forecaster_{i}" for i in range(1, 5)]]
    wf = h[[f"wind_forecaster_{i}" for i in range(1, 5)]]
    sf = h[[f"solar_forecaster_{i}" for i in range(1, 5)]]
    g["L"] = lf.mean(1)
    g["W"] = wf.to_numpy() @ np.array([0.665, 0.212, 0.053, 0.070])
    g["S"] = sf.to_numpy() @ np.array([0.368, 0.070, 0.374, 0.188])
    g["R"] = g.L - g.W - g.S
    g["util"] = g.R / h.thermal_announced_mw
    g["wlev"], g["slev"] = g.W / h.wind_installed_mw, g.S / h.solar_installed_mw
    g["load_std"], g["wind_std"], g["solar_std"] = lf.std(1), wf.std(1), sf.std(1)
    g["s_hourly"], g["s_blend"] = _S_HOURLY, _S_BLEND
    # Point-in-time lags: D-1 clearing (all hours) and D-1 settlement for hours 00..11 only; older days fully.
    x = h.da - h.fair
    spread = h.settle - h.da
    dm = lambda s: s.groupby(_day).mean()  # noqa: E731
    prev, prev2 = _day - pd.Timedelta(days=1), _day - pd.Timedelta(days=2)
    g["x_lag_day"] = dm(x).reindex(prev).to_numpy()
    g["x_lag_hour"] = x.reindex(h.index - pd.Timedelta(hours=24)).to_numpy()
    g["da_lag_hour"] = h.da.reindex(h.index - pd.Timedelta(hours=24)).to_numpy()
    g["da_lag_day"] = dm(h.da).reindex(prev).to_numpy()
    g["fair_lag_hour"] = h.fair.reindex(h.index - pd.Timedelta(hours=24)).to_numpy()
    g["net_lag_day"] = dm(h.net / h.cap).reindex(prev).to_numpy()
    morning = h.index.hour < 12
    g["spread_morn_lag"] = spread[morning].groupby(_day[morning]).mean().reindex(prev).to_numpy()
    g["settle_minus_fair_morn_lag"] = (h.settle - h.fair)[morning].groupby(_day[morning]).mean().reindex(prev).to_numpy()
    full = dm(spread)
    cal = pd.date_range(full.index.min(), full.index.max(), freq="D")
    g["spread_d2"] = full.reindex(prev2).to_numpy()
    g["spread_7d"] = full.reindex(cal).rolling(7, min_periods=3).mean().reindex(prev2).to_numpy()
    g["absspread_7d"] = dm(spread.abs()).reindex(cal).rolling(7, min_periods=3).mean().reindex(prev2).to_numpy()
    # Rival pressure yesterday: clearing with our book removed minus our center, same hour on D-1.
    x0 = pd.Series([clear(c, [], [], [], [])[0] for c in _residual], index=h.index) - h.fair
    g["x0_lag_hour"] = x0.reindex(h.index - pd.Timedelta(hours=24)).to_numpy()
    g["x0_lag_day"] = dm(x0).reindex(prev).to_numpy()
    return g


_S_HOURLY, _S_BLEND = _forecasts()
_CACHE = WORK / "quick_cache.pkl"
if _CACHE.exists():
    G, _BASE = pickle.loads(_CACHE.read_bytes())
else:
    G = _gate_frame()
    _BASE = {}


def make_book(scale, s=None, k=None, clip=None, span_buy=None, span_sell=None, buf_buy=4.5, buf_sell=4.5,
              midday=(10, 15), mid_min=18.0, center_shift=0.0):
    """Rungs of the live rule with any setting overridden. s = forecast array (default G.s_blend),
    center_shift = EUR/MWh scalar or per-hour array added to the center. Returns bid, buy MW, ask, sell MW."""
    cfg = LIVE[scale]
    return rule_book(_hours, G.s_blend.to_numpy() if s is None else np.asarray(s, float),
                     k=cfg["k"] if k is None else k, clip=cfg["clip"] if clip is None else clip,
                     buy=(buf_buy, cfg["span"] if span_buy is None else span_buy),
                     sell=(buf_sell, cfg["span"] if span_sell is None else span_sell),
                     midday=midday, mid_min=mid_min, scale=scale, extra_shift=center_shift)


def blend_with_day(hourly):
    """Return the live-style blend for a NEW hourly forecast array: hourly + 0.5 * (day model - hourly's day mean).

    The day model is the stored walk-forward day-level forecast (pred2); where it is missing the blend is `hourly`."""
    hourly = np.asarray(hourly, float)
    p2 = pd.read_parquet("pred2_s_hat.parquet").s_hat.reindex(_hours.index)
    day_pred = p2.groupby(_day).transform("mean").to_numpy()
    own_mean = pd.Series(hourly, index=_hours.index).groupby(_day).transform("mean").to_numpy()
    return np.where(np.isfinite(day_pred), hourly + 0.5 * (day_pred - own_mean), hourly)


def live_book(scale):
    """The book the writer posts now (60 MW: k 1, clip 20, span 14; 180 MW: k 1, clip 20, span 18)."""
    return make_book(scale)


def center(scale):
    """Per-hour ladder center of the live rule: fair + k * clip(s_blend)."""
    cfg = LIVE[scale]
    return G.fair.to_numpy() + cfg["k"] * np.clip(G.s_blend.to_numpy(), -cfg["clip"], cfg["clip"])


def _daily(book, scale, fb):
    bid, bv, ask, sv = (np.asarray(a, float) for a in book)
    cap = _hours.cap.to_numpy() * scale
    if (bv.sum(1) > cap + 1e-6).any() or (sv.sum(1) > cap + 1e-6).any():
        raise ValueError("per-side MW exceeds the cap in some hour")
    if ((bv > 0).sum(1) > 10).any() or ((sv > 0).sum(1) > 10).any():
        raise ValueError("more than 10 rungs on a side")
    if (bv < 0).any() or (sv < 0).any() or not np.isfinite(bid[bv > 0]).all() or not np.isfinite(ask[sv > 0]).all():
        raise ValueError("negative MW or non-finite limit")
    res = evaluate(_hours, _residual, (bid, bv, ask, sv), feedback=fb * FEEDBACK, native_scale=scale)
    return res.pnl.groupby(_day).sum(), float(res.net.abs().mean())


def grade(label, book_fn, save=True):
    """Print and return the idea's EUR difference versus the live rule (positive = better than live).

    d = total over 349 days, t = paired daily t-stat, h1/h2 = chronological halves, rec = days from
    2026-05-26 (newest regime), fb2 = total if settlement feedback is twice the estimate."""
    out = {"label": label}
    parts = []
    for scale in (1.0, 3.0):
        for fb in (1, 2):
            if (scale, fb) not in _BASE:
                _BASE[(scale, fb)] = _daily(live_book(scale), scale, fb)[0]
            daily, absnet = _daily(book_fn(scale), scale, fb)
            d = daily - _BASE[(scale, fb)]
            tag = f"{int(60 * scale)}"
            if fb == 1:
                t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if d.std() > 0 else 0.0
                h1, h2 = (x.sum() for x in np.array_split(d, 2))
                out.update({f"d{tag}": d.sum(), f"t{tag}": t, f"h1_{tag}": h1, f"h2_{tag}": h2,
                            f"rec{tag}": d[d.index >= _REC].sum(), f"absnet{tag}": absnet})
                parts.append(f"{tag}MW d {d.sum()/1e3:+.0f}k t {t:+.2f} h1 {h1/1e3:+.0f} h2 {h2/1e3:+.0f} rec {d[d.index >= _REC].sum()/1e3:+.0f}")
            else:
                out[f"fb2_{tag}"] = d.sum()
                parts.append(f"fb2 {d.sum()/1e3:+.0f}k")
    print(f"{label:40} " + " | ".join(parts), flush=True)
    if save:
        with RESULTS.open("a") as f:
            f.write(json.dumps({k: (float(v) if not isinstance(v, str) else v) for k, v in out.items()}) + "\n")
    return out


if __name__ == "__main__":
    grade("live (must be zero)", live_book, save=False)
    _CACHE.write_bytes(pickle.dumps((G, _BASE)))
    print("gate columns:", list(G.columns))
    grade("example: span 10 both scales", lambda sc: make_book(sc, span_buy=10.0, span_sell=10.0), save=False)
    grade("example: no tilt", lambda sc: make_book(sc, k=0.0), save=False)
