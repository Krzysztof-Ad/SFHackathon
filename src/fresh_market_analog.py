"""Quote both sides using paired historical clearing and settlement scenarios."""

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.linear_model import Ridge


def _features(x):
    """Return gate-only price and neighbor coordinates, preserving hourly order."""
    levels = [x.reindex(columns=[f"{tech}_forecaster_{p}" for p in range(1, 5)]).mean(axis=1)
              for tech in ("load", "wind", "solar")]
    load, wind, solar = levels
    net = (load - wind - solar) / 1000
    hour = x.index.hour * (2 * np.pi / 24)
    thermal = x.reindex(columns=["thermal_announced_mw"]).iloc[:, 0] / 1000
    prices = pd.DataFrame(dict(net=net, thermal=thermal, wind=wind / 1000, solar=solar / 1000,
                               sin=np.sin(hour), cos=np.cos(hour)), index=x.index)
    prices = prices.join(x.reindex(columns=["gas", "coal", "co2"]))
    for knot in (5, 10, 15, 20):
        prices[f"net_above_{knot}"] = (net - knot).clip(lower=0)
    coords = prices[["sin", "cos", "wind", "solar", "net"]].copy()
    coords["revision"] = (x.get("rev_load_9", np.nan) - x.get("rev_wind_9", np.nan)
                          - x.get("rev_solar_9", np.nan))
    return prices.to_numpy(dtype=float), coords.to_numpy(dtype=float)


def _scale(train, predict):
    """Center and scale with training moments, mapping missing inputs to the center."""
    frame = pd.DataFrame(train).replace([np.inf, -np.inf], np.nan)
    center = frame.mean().fillna(0).to_numpy()
    scale = frame.std(ddof=0).fillna(0).clip(lower=1e-6).to_numpy()
    def transform(values):
        return np.where(np.isfinite(values), (values - center) / scale, 0).clip(-8, 8)
    return transform(train), transform(predict)


def orders(train_x, train_y, predict_x):
    """Return limits in EUR/MWh and per-side cap fractions for the supplied UTC hours."""
    columns = ["buy_limit", "sell_limit", "buy_fraction", "sell_fraction"]
    book = pd.DataFrame(index=predict_x.index, columns=columns, dtype=float)
    book[columns[2:]] = 0.
    if predict_x.empty:
        return book
    cutoff = predict_x.index.min().normalize() - pd.Timedelta(days=1)
    labels = train_y.reindex(train_x.index)[["day_ahead_price_eur_mwh", "realised_price_eur_mwh"]]
    keep = (train_x.index < cutoff) & np.isfinite(labels).all(axis=1)
    if keep.sum() < 120:
        return book
    prices, coords = _features(train_x.loc[keep])
    future_prices, future_coords = _features(predict_x)
    prices, future_prices = _scale(prices, future_prices)
    coords, future_coords = _scale(coords, future_coords)
    clearing, realised = labels.loc[keep].to_numpy().T
    center = Ridge(alpha=10).fit(prices, clearing)
    residual = clearing - center.predict(prices)
    spread = realised - clearing
    neighbors = cKDTree(coords).query(future_coords, k=min(180, len(coords)))[1]
    for i, (base, near) in enumerate(zip(center.predict(future_prices), neighbors)):
        scenario = base + residual[near]
        limits = np.unique(np.round(np.quantile(scenario, np.linspace(.025, .975, 15)), 2))
        # Require a small execution cushion, and charge each hypothetical fill for impact.
        buy = (scenario[:, None] < limits - 0.5) * (spread[near, None] - 1.5)
        sell = (scenario[:, None] > limits + 0.5) * (-spread[near, None] - 1.5)
        def value(payoff):
            return payoff.mean(axis=0) - payoff.std(axis=0) / np.sqrt(len(near))
        b, s = value(buy), value(sell)
        # Final row/column represents abstention, so either side can trade alone.
        pair = np.r_[b, 0.][:, None] + np.r_[s, 0.][None, :]
        pair[:-1, :-1][limits[:, None] >= limits[None, :]] = -np.inf
        bi, si = np.unravel_index(pair.argmax(), pair.shape)
        for side, idx, edge in [(0, bi, b), (1, si, s)]:
            if idx < len(limits) and edge[idx] > 0:
                book.iat[i, side] = limits[idx]
                book.iat[i, side + 2] = min(edge[idx] / 5., 1.)
    return book
