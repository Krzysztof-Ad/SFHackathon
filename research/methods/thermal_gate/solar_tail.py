"""Test whether gate-known morning solar downside predicts settlement spread and incremental 60 MW cash."""

import argparse
import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_pinball_loss, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from candidate import db, frozen_training, gates, v
from dose import prices, V5
from frozen import DATA
from v5_score import clear_many, strip

OUT = DATA / "morning-pv-tail"
SOLAR = [
    "pv_cf",
    "provider_bias",
    "provider_sd",
    "revision",
    "prior_same_error_cf",
    "prior_morning_error_cf",
    "hour",
    "season_sin",
    "season_cos",
]
PRICE = [
    "util",
    "wind_bias",
    "load_bias",
    "prior_morning_spread",
    "hour",
    "season_sin",
    "season_cos",
    "mean_error_gw",
]
TAIL = ["downside_gw", "downside_nonfloor_gw"]
ALPHA = 0.20


def panel(h):
    """Construct only 06–11 UTC forecasts. D−1 actuals can enter only from fully released products ending by 12 UTC."""
    h = h.sort_index()
    h = h[(h.index.hour >= 6) & (h.index.hour <= 11)]
    assert h.index.is_unique
    pv, eq, providers = v._da_weighted(h, "solar")
    w, weq, _ = v._da_weighted(h, "wind")
    load, leq, _ = v._da_weighted(h, "load")
    capacity = h.solar_installed_mw.clip(lower=1)
    e = (h.solar_mw - pv) / capacity
    spread = h[v.SETTLE] - h[v.CLEAR]
    d = h.index.normalize()

    def prev(series):
        g = series.groupby(d)
        av = g.mean().where(g.count() == 6)
        return av.reindex(d - pd.Timedelta(days=1)).to_numpy()

    frame = pd.DataFrame(
        dict(
            pv_cf=pv / capacity,
            provider_bias=(eq - pv) / capacity,
            provider_sd=providers.std(axis=1) / capacity,
            revision=h.rev_solar_1_9 / capacity,
            prior_same_error_cf=e.reindex(h.index - pd.Timedelta(days=1)).to_numpy(),
            prior_morning_error_cf=prev(e),
            hour=h.index.hour,
            season_sin=np.sin(2 * np.pi * h.index.dayofyear / 365.25),
            season_cos=np.cos(2 * np.pi * h.index.dayofyear / 365.25),
            util=(load - w - pv) / h.thermal_announced_mw.clip(lower=1),
            wind_bias=(weq - w) / 1000,
            load_bias=(leq - load) / 1000,
            prior_morning_spread=prev(spread),
            capacity=capacity,
            actual_error_cf=e,
            spread=spread,
        ),
        index=h.index,
    )
    return frame


def predictions(f, fit):
    """Predict calibrated q20, lower-tail expected error, and conditional mean from the stored solar calibration."""
    mean, quantile, threshold, adjust = fit
    g = f.copy()
    g["mean_cf"] = mean.predict(g[SOLAR])
    raw = quantile.predict(g[SOLAR])
    bucket = (g.pv_cf >= threshold).astype(int).to_numpy()
    g["q20_cf"] = raw + np.array([adjust[k][0] for k in bucket])
    g["es20_cf"] = g.q20_cf + np.array([adjust[k][1] for k in bucket])
    g["mean_error_gw"] = g.mean_cf * g.capacity / 1000
    g["downside_gw"] = ((g.mean_cf - g.es20_cf) * g.capacity / 1000).clip(lower=0)
    g["downside_nonfloor_gw"] = g.downside_gw * (g.util > 0.185)
    return g


def fit():
    """Use separate chronological blocks for MW forecast fitting, conformal quantile calibration and price response fitting."""
    train_file = OUT / "train.parquet"
    if (OUT / "fit.json").exists():
        raise FileExistsError("The dated experiment already has a frozen fit")
    h, _ = frozen_training("physical")
    p = panel(h)
    p.to_parquet(train_file)
    first = p.loc[:"2024-05-30"].dropna(subset=["actual_error_cf"])
    cal = p.loc["2024-06-01":"2024-09-29"].dropna(subset=["actual_error_cf"])
    pr = p.loc["2024-10-01":"2025-03-30"].dropna(subset=["spread"])
    config = dict(
        max_iter=90,
        max_leaf_nodes=10,
        min_samples_leaf=40,
        l2_regularization=5,
        early_stopping=False,
        random_state=17,
    )
    mean = HistGradientBoostingRegressor(**config).fit(
        first[SOLAR], first.actual_error_cf
    )
    quantile = HistGradientBoostingRegressor(
        loss="quantile", quantile=ALPHA, **config
    ).fit(first[SOLAR], first.actual_error_cf)
    boundary = first.pv_cf.median()
    residual = cal.actual_error_cf - quantile.predict(cal[SOLAR])
    adj = {}
    for k in [0, 1]:
        z = residual[((cal.pv_cf >= boundary).astype(int) == k)]
        bias = z.quantile(ALPHA)
        tail = z[z <= bias].mean() - bias
        adj[k] = (bias, tail)
    solar = (mean, quantile, boundary, adj)
    px = predictions(pr, solar)
    models = {}
    for label, cols in [("direct_mean", PRICE), ("direct_tail", PRICE + TAIL)]:
        models[label] = make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=50)
        ).fit(px[cols], px.spread)
    threshold = px.downside_gw.quantile(0.75)
    obj = (solar, models, threshold)
    file = OUT / "fit.pkl"
    file.write_bytes(pickle.dumps(obj))
    meta = dict(
        first=str(first.index.min()),
        last_mean=str(first.index.max()),
        last_calibration=str(cal.index.max()),
        last_price=str(px.index.max()),
        n=[len(first), len(cal), len(px)],
        alpha=ALPHA,
        threshold_gw=threshold,
        quantile_split_cf=boundary,
        adjustments=adj,
        model_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
        train_sha256=hashlib.sha256(train_file.read_bytes()).hexdigest(),
    )
    (OUT / "fit.json").write_text(json.dumps(meta, indent=2))
    print(meta, flush=True)


def load():
    b = (OUT / "fit.pkl").read_bytes()
    meta = json.loads((OUT / "fit.json").read_text())
    if hashlib.sha256(b).hexdigest() != meta["model_sha256"]:
        raise ValueError("Changed solar fit")
    return pickle.loads(b)


def forecast(f, model):
    solar, models, threshold = model
    g = predictions(f, solar)
    for name, cols in [("direct_mean", PRICE), ("direct_tail", PRICE + TAIL)]:
        g[name] = models[name].predict(g[cols])
    g["high_downside"] = g.downside_gw >= threshold
    return g


def metrics(g):
    """Check solar interval coverage, realized severity, spread error and gate-risk discrimination on later dates."""
    g = g.dropna(subset=["actual_error_cf", "spread"])
    for name, sub in [("all", g), *g.groupby("high_downside")]:
        ev = sub.actual_error_cf <= sub.q20_cf
        print(
            name,
            len(sub),
            "q20 coverage / predicted ES / actual event mean GW / observed spread / direct mean,tail / RMSE / corr / pinball",
            np.round(
                [
                    ev.mean(),
                    (sub.loc[ev, "es20_cf"] * sub.loc[ev, "capacity"] / 1000).mean(),
                    (
                        sub.loc[ev, "actual_error_cf"] * sub.loc[ev, "capacity"] / 1000
                    ).mean(),
                    sub.spread.mean(),
                    sub.direct_mean.mean(),
                    sub.direct_tail.mean(),
                    *[
                        np.sqrt(mean_squared_error(sub.spread, sub[c]))
                        for c in ["direct_mean", "direct_tail"]
                    ],
                    *[sub.spread.corr(sub[c]) for c in ["direct_mean", "direct_tail"]],
                    mean_pinball_loss(sub.actual_error_cf, sub.q20_cf, alpha=ALPHA),
                ],
                3,
            ),
            flush=True,
        )
    ev = g.actual_error_cf <= g.q20_cf
    print(
        "Observed spread in PV tail / outside",
        g.loc[ev, "spread"].mean(),
        g.loc[~ev, "spread"].mean(),
        flush=True,
    )


def grade(start, end):
    model = load()
    h, _ = gates()
    actual = panel(h)
    sigs = []
    scores = []
    with db() as conn:
        for d in pd.date_range(start, end, tz="UTC"):
            day = str(d.date())
            root = V5 / f"{day}.json"
            path = DATA / "gate-inputs" / f"hourly-{day}.parquet"
            curves = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            if not all(p.exists() for p in [root, path, curves]):
                continue
            r = json.loads(root.read_text())
            off = conn.execute(
                "select data from results where round_id=? and complete=1",
                (r["round_id"],),
            ).fetchone()
            if not off:
                continue
            off = json.loads(off[0])
            if off.get("voided_by"):
                continue
            gate = pd.read_parquet(path)
            for label in ["solar_mw", v.SETTLE]:
                gate.loc[gate.index >= d - pd.Timedelta(hours=12), label] = np.nan
            ev = panel(gate)
            ev = ev[ev.index.normalize() == d]
            sig = forecast(ev, model)
            sig[["actual_error_cf", "spread"]] = actual[
                ["actual_error_cf", "spread"]
            ].reindex(sig.index)
            sigs.append(sig)
            pair = prices(day, r, False)
            if pair is None:
                continue
            q = pair[0]
            market = pd.read_parquet(curves).groupby("delivery_utc")
            orders = pd.DataFrame(off["orders"])
            orders.index = pd.to_datetime(orders.delivery_utc, utc=True)
            pred = pd.read_parquet(V5 / f"forecast-{day}.parquet")
            for t, lev in q.groupby(level=0):
                b = lev.native_buy.to_numpy()
                s = lev.native_sell.to_numpy()
                vol = lev.mw.to_numpy()
                cb = lev.cap5_buy.to_numpy()
                cs = lev.cap5_sell.to_numpy()
                books = {"native": (b, s), "capped": (cb, cs)}
                for name in ["direct_mean", "direct_tail"]:
                    books[name] = (cb, cs)
                    if t in sig.index:
                        target = pred.loc[t, "da"] + np.clip(
                            sig.loc[t, name] / 0.45, -35, 35
                        )
                        shift = np.round(np.clip(target - (b[0] + s[0]) / 2, -5, 5), 4)
                        books[name] = (np.round(b + shift, 4), np.round(s + shift, 4))
                subset = orders.loc[[t]]
                settle = subset.realised_price_eur_mwh.iloc[0]
                res = strip(market.get_group(t), subset)
                for name, (buy, sell) in books.items():
                    pr, bf, sf = clear_many(*res, buy, vol, sell, vol)
                    scores.append(
                        (t, name, (bf - sf) * (settle - pr), bf + sf, bf - sf, pr)
                    )
    sig = pd.concat(sigs)
    sig.to_parquet(OUT / "signals.parquet")
    metrics(sig)
    f = pd.DataFrame(scores, columns=["t", "name", "cash", "mwh", "net", "clear"])
    f.to_parquet(OUT / "score.parquet")
    ds = f.pivot_table(
        index=f.t.dt.normalize(), columns="name", values="cash", aggfunc="sum"
    )
    for label, ref in [
        ("capped", "native"),
        ("direct_mean", "capped"),
        ("direct_tail", "capped"),
        ("direct_tail", "direct_mean"),
        ("direct_tail", "native"),
    ]:
        de = ds[label] - ds[ref]
        m = (len(de) + 1) // 2
        stress = de.sum() - 5 * (
            f.loc[f.name == label, "mwh"].sum() - f.loc[f.name == ref, "mwh"].sum()
        )
        print(
            label,
            ref,
            len(ds),
            str(ds.index.max().date()),
            "gain/early/late/less best/median/wins/worst cash/stress5",
            np.round(
                [
                    de.sum(),
                    de.iloc[:m].sum(),
                    de.iloc[m:].sum(),
                    de.sum() - de.max(),
                    de.median(),
                    (de > 0).sum(),
                    ds[label].min(),
                    stress,
                ],
                2,
            ),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["fit", "grade"])
    p.add_argument("--start", default="2025-07-31")
    p.add_argument("--end", default="2025-10-08")
    a = p.parse_args()
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if a.action == "fit":
        fit()
    else:
        grade(a.start, a.end)
