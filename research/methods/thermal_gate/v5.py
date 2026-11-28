"""Reconstruct Karol's June 3 V5 physical architecture and publish paper-only phase-matched books."""

import argparse
import hashlib
import json
import pickle
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LinearRegression
from threadpoolctl import threadpool_limits
from candidate import DAY, HOUR, fit_prices, gates, predict, v
from physical import feats, error
from frozen import DATA, HERE, load_model
from connection import connect

OUT = DATA / "v5"
START = pd.Timestamp("2025-06-04", tz="UTC")
WEIGHTS = np.array([1.5, 1.4, 1.3, 1.15, 1, 0.9, 0.8, 0.7, 0.65, 0.6])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(day):
    return START + 14 * ((day - START).days // 14) * DAY


def inputs(ev, ctx):
    """Add full gate-brief shape and the latest seven released same-hour physical errors to the four target models."""
    x = feats(ev, ctx)
    day = ev.index.normalize()
    for source in ["solar", "wind", "load", "util"]:
        col = source if source == "util" else "da_" + source
        x["day_mean_" + source] = x[col].groupby(day).transform("mean")
    res = x.da_res.groupby(day)
    peak = res.transform("max")
    x["day_max_util"] = x.util.groupby(day).transform("max")
    x["day_res_swing"] = peak - res.transform("min")
    x["rel_to_day_peak_res"] = x.da_res - peak
    x["da_res_ramp_3h"] = x.da_res - res.shift(3).fillna(res.transform("first"))
    x["pos_res_ramp_3h"] = x.da_res_ramp_3h.clip(lower=0)
    history = error(ctx)
    before = ev.index - pd.to_timedelta(np.where(ev.index.hour < 12, 1, 2), unit="D")
    for name, col in [("th", "sh_roll7_th_gap"), ("solar", "sh_roll7_s_err")]:
        values = pd.concat(
            [
                history[name].reindex(before - i * DAY).set_axis(ev.index)
                for i in range(7)
            ],
            axis=1,
        )
        x[col] = values.mean(axis=1)
    # r30_load_err, dm1_h11_wind/th and DA capacity-factor squares are supplied by the pinned physical feature builder.
    return x


def fit(first):
    """Fit the 14-day model block with a fixed 36h embargo so its bytes can be ready before the first gate."""
    root = OUT / "fits" / str(first.date())
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (root / "receipt.json").exists():
        return
    cutoff = first - 36 * HOUR
    h, q = gates()
    if h[v.SETTLE].dropna().index.max() < cutoff - HOUR:
        raise ValueError("The embargoed training outcomes have not released")
    # All 24 forecasts of the final training day came from its own D-1 brief. Mask outcomes after cutoff.
    ev = h.loc[h.index < cutoff.normalize() + DAY].copy()
    ev.loc[
        ev.index >= cutoff,
        [v.CLEAR, v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
    ] = np.nan
    ev.to_parquet(root / "training-gates.parquet")
    q = q[q.index < cutoff]
    q.to_parquet(root / "prompt.parquet")
    train = ev.dropna(subset=[v.CLEAR, v.SETTLE])
    da = fit_prices(train, q)
    x = inputs(ev, ev)
    err = error(ev)
    y = ev[v.SETTLE] - ev[v.CLEAR]
    keep = err.notna().all(axis=1) & y.notna()
    law = LinearRegression().fit(err[keep], y[keep])
    old = load_model("physical.pkl")[1]
    models = {}
    for name, (ridge, tree) in old.items():
        ok = err[name].notna() & (ev.index < cutoff)
        models[name] = (
            clone(ridge).fit(x[ok], err.loc[ok, name]),
            clone(tree).fit(x[ok], err.loc[ok, name]),
        )
    file = root / "model.pkl"
    file.write_bytes(pickle.dumps((da, models, law, tuple(x.columns))))
    stamp = dict(
        block=str(first.date()),
        end_exclusive=str(cutoff),
        training_rows=len(train),
        published=str(pd.Timestamp.now(tz="UTC")),
        training_sha256=digest(root / "training-gates.parquet"),
        prompt_sha256=digest(root / "prompt.parquet"),
        model_sha256=digest(file),
    )
    temp = root / "receipt.pending"
    temp.write_text(json.dumps(stamp, indent=2))
    temp.replace(root / "receipt.json")
    print("fit ready", first.date(), len(train), stamp["model_sha256"], flush=True)


def load(day):
    root = OUT / "fits" / str(block(day).date())
    stamp = json.loads((root / "receipt.json").read_text())
    if digest(root / "model.pkl") != stamp["model_sha256"]:
        raise ValueError("V5 fit digest changed")
    return pickle.loads((root / "model.pkl").read_bytes()), stamp


def forecast(day, estimators):
    """Price a delivery day from the archived predeadline gate snapshot, embargoed physical lags and clipped trail."""
    path = DATA / "gate-inputs" / f"hourly-{day.date()}.parquet"
    h = pd.read_parquet(path)
    q = pd.read_parquet(path.with_name(f"prompt-{day.date()}.parquet"))
    ctx = h[h.index < day]
    ev = h.loc[(h.index >= day) & (h.index < day + DAY)]
    if len(ev) != 24:
        raise ValueError("Incomplete delivery brief")
    da_model, models, law, cols = estimators
    base = predict(h, q, ev.index, da_model)
    x = inputs(ev, ctx).reindex(columns=cols)
    er = pd.DataFrame(
        {
            name: (ridge.predict(x) + tree.predict(x)) / 2
            for name, (ridge, tree) in models.items()
        },
        index=ev.index,
    )
    pure = law.predict(er)
    gate = day - 12 * HOUR
    trailing = (ctx[v.SETTLE] - ctx[v.CLEAR]).reindex(
        pd.date_range(gate - DAY, periods=24, freq="h")
    )
    trail = trailing[np.isfinite(trailing)].clip(-140, 140)
    spread = 0.75 * pure + 0.25 * trail.mean() if len(trail) >= 18 else pure
    return er.assign(
        da=base.da,
        util=x.util,
        physical_spread=pure,
        trail=trail.mean(),
        trail_hours=len(trail),
        spread=spread,
        center=base.da + np.clip(spread / 0.45, -35, 35),
    )


def orders(f, cap, rows, price_floor=-500, price_cap=1200):
    """Construct front-loaded two-sided orders at exact kW volume resolution using decoupled rung economics."""
    weights = WEIGHTS if rows == 10 else np.array([1.0])
    if rows not in (1, 10):
        raise ValueError("Unsupported row count")
    raw = cap * 1000 * weights / weights.sum()
    kw = np.floor(raw).astype(int)
    kw[np.argsort(-(raw - kw), kind="stable")[: round(cap * 1000) - kw.sum()]] += 1
    volumes = kw / 1000
    qmid = np.cumsum(volumes) - volumes / 2
    grid = np.linspace(0, 1, rows)
    slope = np.array([v._regime_lambda(u) for u in f.util])
    off = 2 * (4 + 6 * grid**1.25) + 5 * slope[:, None] * qmid
    idx = pd.MultiIndex.from_product(
        [f.index, range(rows)], names=["delivery_utc", "rung"]
    )
    center = f.center.to_numpy()[:, None]
    return pd.DataFrame(
        dict(
            buy=(center - off).clip(price_floor, price_cap).round(4).ravel(),
            sell=(center + off).clip(price_floor, price_cap).round(4).ravel(),
            mw=np.tile(volumes, len(f)),
        ),
        index=idx,
    )


def reconstruct(end):
    """Reprice gate snapshots in chronological model blocks without attributing prospective status."""
    dest = OUT / "retrospective"
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    prior = None
    for day in pd.date_range(START, pd.Timestamp(end, tz="UTC"), freq="D"):
        if not (DATA / "gate-inputs" / f"hourly-{day.date()}.parquet").exists():
            continue
        if prior != block(day):
            fit(block(day))
            estimators, _ = load(day)
            prior = block(day)
        forecast(day, estimators).to_parquet(dest / f"{day.date()}.parquet")


def watch():
    """Register the forecast and complete book for the official caps, and prepare each next fortnight's fit."""
    dest = OUT / "forward"
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    current = None
    fitting = None
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                paths = sorted((DATA / "gate-inputs").glob("hourly-*.parquet"))
                if paths:
                    path = paths[-1]
                    day = pd.Timestamp(path.stem[7:], tz="UTC")
                    for eligible in [block(day), block(day + DAY)]:
                        if not (
                            OUT / "fits" / str(eligible.date()) / "receipt.json"
                        ).exists() and (fitting is None or fitting.poll() is not None):
                            fitting = subprocess.Popen(
                                [
                                    sys.executable,
                                    str(HERE / "v5.py"),
                                    "fit",
                                    str(eligible.date()),
                                ]
                            )
                    src = DATA / f"forward-{day.date()}.json"
                    if not src.exists():
                        src = DATA / "multirow" / f"centers-{day.date()}.json"
                    file = dest / f"{day.date()}.json"
                    if (
                        src.exists()
                        and not file.exists()
                        and (
                            OUT / "fits" / str(block(day).date()) / "receipt.json"
                        ).exists()
                    ):
                        origin = json.loads(src.read_text())
                        if pd.Timestamp.now(tz="UTC") < pd.Timestamp(
                            origin["deadline"]
                        ):
                            if current != block(day):
                                estimators, fit_stamp = load(day)
                                current = block(day)
                            products = forecast(day, estimators)
                            caps = origin["order_constraints"]
                            book = orders(
                                products,
                                caps["max_buy_mw_per_product"],
                                caps["max_orders_per_side_per_product"],
                                caps["price_floor_eur_mwh"],
                                caps["price_cap_eur_mwh"],
                            )
                            prices = dest / f"forecast-{day.date()}.parquet"
                            products.to_parquet(prices)
                            levels = dest / f"orders-{day.date()}.parquet"
                            book.to_parquet(levels)
                            untrailed = products.assign(
                                center=products.da
                                + (products.physical_spread / 0.45).clip(-35, 35)
                            )
                            raw_levels = dest / f"orders-no-trail-{day.date()}.parquet"
                            orders(
                                untrailed,
                                caps["max_buy_mw_per_product"],
                                caps["max_orders_per_side_per_product"],
                                caps["price_floor_eur_mwh"],
                                caps["price_cap_eur_mwh"],
                            ).to_parquet(raw_levels)
                            after = client.get_game_status()
                            if (
                                str(after["current_round"]["id"]) == origin["round_id"]
                                and after["current_round"]["state"] == "open"
                                and after["server_time"]
                                < pd.Timestamp(origin["deadline"])
                            ):
                                receipt = dict(
                                    game_id=origin["game_id"],
                                    round_id=origin["round_id"],
                                    delivery_day=str(day.date()),
                                    gate=origin["gate"],
                                    deadline=origin["deadline"],
                                    server_after_book=str(after["server_time"]),
                                    order_constraints=caps,
                                    forecast_sha256=digest(prices),
                                    orders_sha256=digest(levels),
                                    no_trail_sha256=digest(raw_levels),
                                    pricing_code_sha256=digest(Path(__file__)),
                                    source_sha256=digest(src),
                                    feature_sha256=digest(path),
                                    model=fit_stamp,
                                )
                                tmp = file.with_suffix(".pending")
                                tmp.write_text(json.dumps(receipt, indent=2))
                                tmp.replace(file)
                                print(
                                    "V5 registered",
                                    day.date(),
                                    after["server_time"],
                                    caps["max_buy_mw_per_product"],
                                    flush=True,
                                )
            except Exception as exc:
                print(type(exc).__name__, str(exc), flush=True)
            time.sleep(1.25)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["fit", "reconstruct", "watch"])
    p.add_argument("day", nargs="?")
    a = p.parse_args()
    with threadpool_limits(limits=1):
        if a.action == "watch":
            watch()
        elif a.action == "fit":
            fit(pd.Timestamp(a.day, tz="UTC"))
        else:
            reconstruct(a.day)
