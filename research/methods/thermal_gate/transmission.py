"""Fit floor/sunset conditional physical price responses at the March cutoff and replay frozen one-row books."""

import argparse
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from threadpoolctl import threadpool_limits
from candidate import DAY, HOUR, frozen_training, gates, v
from frozen import DATA, load_model
from physical import error, phys_forecast

OUT = DATA / "transmission"


def features(ev, errors):
    """Build regime indicators from gate forecasts and their interactions with signed physical errors in GW."""
    residual = (
        v._da_weighted(ev, "load")[0]
        - v._da_weighted(ev, "wind")[0]
        - v._da_weighted(ev, "solar")[0]
    )
    util = residual / ev.thermal_announced_mw.clip(lower=1)
    floor = (util <= 0.185).astype(float)
    sunset = (
        (ev.index.hour >= 15)
        & (ev.index.hour <= 18)
        & (residual.groupby(ev.index.normalize()).diff() > 0)
    ).astype(float)
    x = errors / 1000
    return pd.concat(
        [
            x,
            floor.rename("floor"),
            sunset.rename("sunset"),
            x.mul(floor, axis=0).add_prefix("floor_"),
            x.mul(sunset, axis=0).add_prefix("sunset_"),
        ],
        axis=1,
    )


def fit():
    """Estimate the original linear response plus regime intercepts and four regime slope adjustments."""
    h, _ = frozen_training("physical")
    y = h[v.SETTLE] - h[v.CLEAR]
    x = features(h, error(h))
    keep = x.notna().all(axis=1) & y.notna()
    law = LinearRegression().fit(x[keep], y[keep])
    data = dict(
        first=str(h.index[keep][0]),
        last=str(h.index[keep][-1]),
        rows=int(keep.sum()),
        intercept=float(law.intercept_),
        coefficients=dict(zip(x.columns, law.coef_)),
        in_sample_r2=law.score(x[keep], y[keep]),
    )
    OUT.mkdir(mode=0o700, exist_ok=True)
    (OUT / "response.json").write_text(json.dumps(data, indent=2) + "\n")
    return data


def price(ev, errors, native, response):
    """Reprice the same DA forecast, physical forecast errors, and V3 spread with the conditional response only."""
    x = features(ev, errors)
    conditional = x @ pd.Series(response["coefficients"]) + response["intercept"]
    out = native.copy()
    out["native_sp2"] = native.sp2
    out["floor"] = x.floor
    out["sunset"] = x.sunset
    out["sp2"] = native.sp2 + (conditional - native.sp2physical) / 2
    half = (native.sell_limit - native.buy_limit) / 2
    center = native.da + (2 * out.sp2).clip(-35, 35)
    out["phys_buy"] = (center - half).clip(-500, 1200).round(4)
    out["phys_sell"] = (center + half).clip(-500, 1200).round(4)
    return out


def replay(end):
    """Reconstruct the April holdout and reprice the available June vintage snapshots through the specified date."""
    response = fit()
    h, _ = gates()
    early = pd.read_parquet(DATA / "reconstructed.parquet").join(
        pd.read_parquet(DATA / "physical-reconstructed.parquet")
    )
    forecasts = early[["load_f", "wind_f", "solar_f", "th_f"]].rename(
        columns=lambda c: c[:-2]
    )
    frames = [price(h.loc[early.index], forecasts, early, response)]
    model = load_model("physical.pkl")
    for path in sorted((DATA / "gate-inputs").glob("hourly-*.parquet")):
        d = pd.Timestamp(path.stem[7:], tz="UTC")
        if str(d.date()) > end:
            continue
        native_path = DATA / f"forward-{d.date()}.parquet"
        if not native_path.with_suffix(".json").exists():
            continue
        native = pd.read_parquet(native_path)
        gate = pd.read_parquet(path)
        ev, ctx = gate.loc[native.index], gate.loc[gate.index < d]
        blend, pure, errors = phys_forecast(ev, ctx, model)
        if not (
            np.allclose(blend, native.sp2, atol=1e-8, rtol=0)
            and np.allclose(pure, native.sp2physical, atol=1e-8, rtol=0)
        ):
            raise ValueError(f"Frozen physical forecasts differ on {d.date()}")
        frames.append(price(ev, errors, native, response))
    pd.concat(frames).to_parquet(OUT / "reconstructed.parquet")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--end",
        required=True,
        help="Inclusive end date of retrospective June comparisons",
    )
    with threadpool_limits(limits=1):
        replay(parser.parse_args().end)
