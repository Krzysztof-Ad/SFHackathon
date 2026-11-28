"""Fit four physical forecast errors and a price response before the April holdout."""

import sys, pickle
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from candidate import CUT, DAY, HOUR, ROOT, frozen_training, gates, v
from frozen import pinned_strategy, load_model
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

v3 = pinned_strategy("v3")


def error(x):
    """Return actual minus gate-forecast MW for the four physical components."""
    return pd.DataFrame(
        dict(
            load=x.demand_mw - v._da_weighted(x, "load")[0],
            wind=x.wind_mw - v._da_weighted(x, "wind")[0],
            solar=x.solar_mw - v._da_weighted(x, "solar")[0],
            th=x.thermal_available_mw - x.thermal_announced_mw,
        ),
        index=x.index,
    )


def feats(ev, ctx):
    """Build physical model inputs for the delivery rows using the earlier released context."""
    phys = v.build_feature_matrices(ev, ctx)[1]
    lag = error(ctx)
    for col in ["wind", "th"]:
        phys["dm1_h11_" + col] = (
            lag[col].reindex(ev.index.normalize() - 13 * HOUR).values
        )
    for k in ["wind", "solar"]:
        phys[k + "_da_cf_sq"] = (phys["da_" + k] / ev[k + "_installed_mw"].clip(1)) ** 2
    return phys


def fit_physical(h):
    """Fit projected physical imbalance and the V3 spread component on gate-aligned released rows."""
    yy = error(h)
    y = h[v.SETTLE] - h[v.CLEAR]
    mask = yy.notna().all(axis=1)
    xs = feats(h, h)
    with threadpool_limits(limits=1):
        law = LinearRegression().fit(yy[mask], y[mask])
        print(
            "training inverse balancing law R2",
            law.score(yy[mask], y[mask]),
            "intercept",
            law.intercept_,
            "coefs",
            law.coef_,
            flush=True,
        )
        models = {}
        for target in yy:
            mask = yy[target].notna()
            ridge = make_pipeline(
                SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=500)
            ).fit(xs[mask], yy[target][mask])
            tree = HistGradientBoostingRegressor(
                max_leaf_nodes=20,
                max_iter=150,
                min_samples_leaf=60,
                l2_regularization=10,
                random_state=17,
                early_stopping=False,
            ).fit(xs[mask], yy[target][mask])
            models[target] = (ridge, tree)
        ref = v3.fit_settlement(h)
    return (
        law,
        models,
        tuple(xs),
        ref.spread_ridge,
        ref.spread_hgb,
        ref.spread_columns,
    )


def trainphysical():
    h, _ = frozen_training("physical")
    h = h[h.index < CUT].dropna(subset=[v.CLEAR, v.SETTLE])
    (ROOT / "physical-refit.pkl").write_bytes(pickle.dumps(fit_physical(h)))


def phys_forecast(ev, ctx, model):
    """Return blended and physical-only EUR/MWh spreads plus four forecast errors in MW."""
    law, models, columns, rr, rt, rcols = model
    xs = feats(ev, ctx).reindex(columns=columns)
    errors = pd.DataFrame(
        {
            name: 0.5 * ridge.predict(xs) + 0.5 * tree.predict(xs)
            for name, (ridge, tree) in models.items()
        },
        index=ev.index,
    )
    spread = law.predict(errors)
    v3x = v3.build_feature_matrices(ev, ctx)[1].reindex(columns=rcols)
    v3_sp = 0.5 * rr.predict(v3x) + 0.5 * rt.predict(v3x)
    return (spread + v3_sp) / 2, spread, errors


def offlinephysical():
    h, q = gates()
    model = load_model("physical.pkl")
    dest = pd.read_parquet(ROOT / "reconstructed.parquet")
    frames = []
    for d, g in dest.groupby(dest.index.normalize()):
        ctx = h[(h.index >= d - 45 * DAY) & (h.index < d)].copy()
        ctx.loc[
            ctx.index >= d - 12 * HOUR,
            [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
        ] = np.nan
        with threadpool_limits(limits=1):
            spmix, sp, err = phys_forecast(h.loc[g.index], ctx, model)
        t = err.add_suffix("_f").join(error(h.loc[g.index]).add_suffix("_actual"))
        t["sp2"] = spmix
        t["sp2physical"] = sp
        half = 0.5 * (g.sell_limit - g.buy_limit)
        center = g.da + np.clip(2 * spmix, -35, 35)
        t["phys_buy"] = (center - half).round(4)
        t["phys_sell"] = (center + half).round(4)
        frames.append(t)
    pd.concat(frames).to_parquet(ROOT / "physical-reconstructed.parquet")


if __name__ == "__main__":
    {"train": trainphysical, "offline": offlinephysical}[sys.argv[1]]()
