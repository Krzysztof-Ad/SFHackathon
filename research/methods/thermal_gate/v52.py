"""Reconstruct the V5.2 zero-new-feed thermal and wind routes on the original embargoed V5 training blocks."""

import argparse
import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import mean_absolute_error, r2_score
from candidate import db, gates, v
from frozen import DATA
from physical import error
from v5 import block, inputs, load as v5_load, digest, OUT as V5
from outer_rung import books
from v5_score import clear_many, strip

OUT = DATA / "v52"
ROUTES = {
    "thermal": ["jump1", "jump2", "jump3", "drop1"],
    "wind": [
        "day_eq_da",
        "day_w1_w3",
        "phase",
        "wind_cf_disagreement",
        "res_fwd3",
        "kink",
    ],
}
SOURCE = "bed24c149184a1bcded2108cd438f28fd403ef34"


def extra(ev, history):
    """Compute delayed-restoration and within-brief wind/ramp features from already published outlooks."""
    day = ev.index.normalize()
    th = history.thermal_announced_mw.sort_index()
    y = ev.thermal_announced_mw
    lag1 = th.reindex(ev.index - pd.Timedelta(days=1)).set_axis(ev.index)
    lag2 = th.reindex(ev.index - pd.Timedelta(days=2)).set_axis(ev.index)
    bottom = th.rolling("72h", min_periods=24).min().reindex(ev.index)
    wind, eq, _ = v._da_weighted(ev, "wind")
    solar = v._da_weighted(ev, "solar")[0]
    load = v._da_weighted(ev, "load")[0]
    w1 = ev.wind_forecaster_1
    w2 = ev.wind_forecaster_2
    w3 = ev.wind_forecaster_3
    wd = w1 - w3
    res = load - wind - solar
    util = res / y.clip(lower=1)
    return pd.DataFrame(
        dict(
            jump1=(y - lag1).clip(lower=0),
            jump2=(y - lag2).clip(lower=0),
            jump3=(y - bottom).clip(lower=0),
            drop1=(lag1 - y).clip(lower=0),
            day_eq_da=(eq - wind).groupby(day).transform("mean"),
            day_w1_w3=wd.groupby(day).transform("mean"),
            phase=wd.groupby(day).diff(),
            wind_cf_disagreement=(wind / ev.wind_installed_mw.clip(lower=1))
            * (w2 - w1),
            res_fwd3=res.groupby(day).shift(-3) - res,
            kink=(0.20 - util).clip(lower=0),
        ),
        index=ev.index,
    )


def fit(first):
    """Refit only the wind and thermal heads on the original earlier-time V5 training artifact, preserving all others."""
    root = OUT / "fits" / str(first.date())
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (root / "receipt.json").exists():
        return
    base, stamp = v5_load(first)
    path = V5 / "fits" / str(first.date()) / "training-gates.parquet"
    if digest(path) != stamp["training_sha256"]:
        raise ValueError("Changed original training snapshot")
    h = pd.read_parquet(path)
    cutoff = pd.Timestamp(stamp["end_exclusive"])
    if cutoff >= first - pd.Timedelta(hours=12):
        raise ValueError("Training cutoff violates first gate")
    yy = error(h)
    xx = inputs(h, h).loc[:, list(base[3])]
    adds = extra(h, h)
    models = {}
    for route, target in [("thermal", "th"), ("wind", "wind")]:
        full = xx.join(adds[ROUTES[route]])
        mask = (xx.index < cutoff) & yy[target].notna()
        pair = base[1][target]
        models[target] = tuple(
            clone(k).fit(full.loc[mask], yy.loc[mask, target]) for k in pair
        )
    file = root / "heads.pkl"
    file.write_bytes(pickle.dumps(models))
    meta = dict(
        block=str(first.date()),
        cutoff=str(cutoff),
        source=SOURCE,
        original_model=stamp["model_sha256"],
        original_training=stamp["training_sha256"],
        heads_sha256=digest(file),
        code_sha256=digest(Path(__file__)),
    )
    (root / "receipt.json").write_text(json.dumps(meta))
    print("fitted", first.date(), flush=True)


def load(first):
    root = OUT / "fits" / str(first.date())
    proof = json.loads((root / "receipt.json").read_text())
    p = root / "heads.pkl"
    if digest(p) != proof["heads_sha256"]:
        raise ValueError("Changed V5.2 heads")
    base, stamp = v5_load(first)
    if stamp["model_sha256"] != proof["original_model"]:
        raise ValueError("V5 parent differs")
    return base, pickle.loads(p.read_bytes())


def predict(d, base, heads):
    """Reproduce both original wind/thermal predictions in gate-time information, then change only their two routes."""
    path = DATA / "gate-inputs" / f"hourly-{d.date()}.parquet"
    h = pd.read_parquet(path)
    ev = h[h.index.normalize() == d]
    ctx = h[h.index < d]
    for col in [v.SETTLE, "wind_mw", "solar_mw", "demand_mw", "thermal_available_mw"]:
        if (
            ev[col].notna().any()
            or ctx.loc[ctx.index >= d - pd.Timedelta(hours=12), col].notna().any()
        ):
            raise ValueError("Unreleased gate labels in prediction inputs")
    rx = json.loads((V5 / "forward" / f"{d.date()}.json").read_text())
    p = V5 / "forward" / f"forecast-{d.date()}.parquet"
    if digest(p) != rx["forecast_sha256"] or pd.Timestamp(
        rx["server_after_book"]
    ) >= pd.Timestamp(rx["deadline"]):
        raise ValueError("Invalid frozen V5 gate proof")
    y = pd.read_parquet(p)
    x = inputs(ev, ctx).loc[:, list(base[3])]
    a = extra(ev, h)
    delta = {}
    for route, target in [("thermal", "th"), ("wind", "wind")]:
        ref = sum(k.predict(x) for k in base[1][target]) / 2
        if not np.allclose(ref, y[target], rtol=0, atol=1e-7):
            raise ValueError("Base prediction differs " + str(d))
        xf = x.join(a[ROUTES[route]])
        y["new_" + target] = sum(k.predict(xf) for k in heads[target]) / 2
        delta[target] = y["new_" + target] - y[target]
    law = base[2]
    if not np.allclose(
        law.predict(y[["load", "wind", "solar", "th"]]),
        y.physical_spread,
        atol=1e-7,
        rtol=0,
    ):
        raise ValueError("Baseline physical law mismatch")
    y["base"] = y.physical_spread
    y["thermal"] = y.base + delta["th"] * law.coef_[3]
    y["wind_route"] = y.base + delta["wind"] * law.coef_[1]
    y["v52"] = y.thermal + delta["wind"] * law.coef_[1]
    return y


def grade(start, end):
    """Replay native and both equal-dose V5 centers on the true 60 MW curves; quantify paired physical prediction changes."""
    h, _ = gates()
    truth = error(h)
    sig = []
    rows = []
    cache = {}
    with db() as c:
        for d in pd.date_range(start, end, tz="UTC"):
            day = str(d.date())
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            rpath = V5 / "forward" / f"{day}.json"
            if not rpath.exists() or not curve.exists():
                continue
            r = json.loads(rpath.read_text())
            res = c.execute(
                "select data from results where complete=1 and round_id=?",
                (r["round_id"],),
            ).fetchone()
            if not res:
                continue
            off = json.loads(res[0])
            if off.get("voided_by"):
                continue
            obj = books(day, r)
            if obj is None:
                continue
            q = obj[0]
            period = block(d)
            if period not in cache:
                fit(period)
                cache[period] = load(period)
            y = predict(d, *cache[period])
            y["true_spread"] = (h[v.SETTLE] - h[v.CLEAR]).reindex(y.index)
            for tname in ["wind", "th"]:
                y["true_" + tname] = truth[tname].reindex(y.index)
            sig.append(y)
            markets = pd.read_parquet(curve).groupby("delivery_utc")
            a = pd.DataFrame(off["orders"])
            a.index = pd.to_datetime(a.delivery_utc, utc=True)
            for t, g in q.groupby(level=0):
                actual = a.loc[[t]]
                rest = strip(markets.get_group(t), actual)
                settle = actual.realised_price_eur_mwh.iloc[0]
                b = g.buy.to_numpy()
                s = g.sell.to_numpy()
                vol = g.mw.to_numpy()
                center = (b[0] + s[0]) / 2
                for method, cap in [
                    ("native", 0),
                    ("base", 5),
                    ("thermal", 5),
                    ("wind_route", 5),
                    ("v52", 5),
                    ("base", 10),
                    ("v52", 10),
                ]:
                    change = (
                        0
                        if cap == 0
                        else np.round(
                            np.clip(
                                y.loc[t, "da"]
                                + np.clip(y.loc[t, method] / 0.45, -35, 35)
                                - center,
                                -cap,
                                cap,
                            ),
                            4,
                        )
                    )
                    bl = np.round(b + change, 4)
                    sl = np.round(s + change, 4)
                    if (
                        bl.min() < r["order_constraints"]["price_floor_eur_mwh"]
                        or sl.max() > r["order_constraints"]["price_cap_eur_mwh"]
                    ):
                        bl, sl = b, s
                    pr, bf, sf = clear_many(*rest, bl, vol, sl, vol)
                    rows.append(
                        (
                            t,
                            method,
                            cap,
                            (bf - sf) * (settle - pr),
                            bf + sf,
                            bf - sf,
                            pr,
                            settle,
                        )
                    )
    z = pd.concat(sig)
    z.to_parquet(OUT / "signals.parquet")
    f = pd.DataFrame(
        rows, columns=["t", "method", "cap", "cash", "mwh", "net", "price", "settle"]
    )
    f.to_parquet(OUT / "hourly.parquet")
    for label, lo, hi in [
        ("all", start, end),
        ("discovery", "2025-07-31", "2025-08-25"),
        ("check", "2025-08-26", "2025-09-09"),
        ("later", "2025-09-10", end),
        ("new", "2025-10-16", end),
    ]:
        g = z.loc[lo:hi].dropna(subset=["true_spread", "true_th", "true_wind"])
        print(
            label,
            "hours",
            len(g),
            "wind and thermal MAE base/new",
            np.round(
                [
                    mean_absolute_error(g["true_" + k], g[n + k])
                    for k in ["wind", "th"]
                    for n in ["", "new_"]
                ],
                2,
            ),
            "R2",
            np.round(
                [
                    r2_score(g["true_" + k], g[n + k])
                    for k in ["wind", "th"]
                    for n in ["", "new_"]
                ],
                4,
            ),
            "spread corr base/th/wind/V52",
            np.round(
                [
                    g.true_spread.corr(g[k])
                    for k in ["base", "thermal", "wind_route", "v52"]
                ],
                4,
            ),
            flush=True,
        )
        x = f[
            (f.t >= pd.Timestamp(lo, tz="UTC"))
            & (f.t < pd.Timestamp(hi, tz="UTC") + pd.Timedelta(days=1))
        ]
        u = x.pivot_table(
            index=x.t.dt.normalize(),
            columns=["method", "cap"],
            values="cash",
            aggfunc="sum",
        )
        for cap in [5, 10]:
            for m in (["thermal", "wind_route", "v52"] if cap == 5 else ["v52"]):
                diff = u[(m, cap)] - u[("base", cap)]
                ix = (len(u) + 1) // 2
                ba = x[(x.method == "base") & (x.cap == cap)].set_index("t")
                alt = x[(x.method == m) & (x.cap == cap)].set_index("t")
                print(
                    label,
                    m,
                    cap,
                    "native/base/alt cash; delta, halves, less-best, wins, worst alt, stress5; corr",
                    np.round(
                        [
                            u[("native", 0)].sum(),
                            u[("base", cap)].sum(),
                            u[(m, cap)].sum(),
                            diff.sum(),
                            diff.iloc[:ix].sum(),
                            diff.iloc[ix:].sum(),
                            diff.sum() - diff.max(),
                            (diff > 0).sum(),
                            u[(m, cap)].min(),
                            diff.sum() - 5 * (alt.net - ba.net).abs().sum(),
                        ],
                        2,
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    from sklearn.metrics import mean_absolute_error, r2_score

    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2025-07-31")
    p.add_argument("--end", default="2025-11-03")
    a = p.parse_args()
    OUT.mkdir(mode=0o700, exist_ok=True, parents=True)
    grade(a.start, a.end)
