"""Revision-directed hourly books with empirically priced fill selection."""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


def _design(x):
    """Return separate calendar/revision and auction-level designs for UTC gate rows."""
    hour = x.index.hour
    direction = pd.DataFrame({f"h{h}": (hour == h).astype(float) for h in range(24)}, index=x.index)
    direction["weekend"] = (x.index.dayofweek >= 5).astype(float)
    for k in (1, 2):
        phase = k * 2 * np.pi * x.index.dayofyear / 365.25
        direction[f"sin{k}"] = np.sin(phase)
        direction[f"cos{k}"] = np.cos(phase)
    price = x.reindex(columns=["gas", "coal", "co2", "thermal_announced_mw"]).copy()
    price["hour"] = hour
    price["weekend"] = direction.weekend
    for tech in ("load", "wind", "solar"):
        price[tech] = x.reindex(columns=[f"{tech}_forecaster_{p}" for p in range(1, 5)]).mean(axis=1)
        for age in (9, 17):
            col = f"rev_{tech}_{age}"
            direction[col] = x.get(col, np.nan)
    price["net_load"] = price.load - price.wind - price.solar
    price["headroom"] = price.thermal_announced_mw - price.net_load
    return direction.replace([np.inf, -np.inf], np.nan), price.replace([np.inf, -np.inf], np.nan)


def orders(train_x, train_y, predict_x):
    """Fit on prior released prices and return hourly EUR/MWh limits and per-side cap fractions."""
    result = pd.DataFrame(index=predict_x.index, columns=["buy_limit", "sell_limit"], dtype=float)
    result[["buy_fraction", "sell_fraction"]] = 0.0
    if predict_x.empty:
        return result
    y = train_y.reindex(train_x.index)[["spread_eur_mwh", "day_ahead_price_eur_mwh"]].dropna()
    y = y[y.index < predict_x.index.min().normalize() - pd.Timedelta(days=1)].sort_index()
    dates = y.index.normalize().unique()
    if len(dates) < 28:
        return result
    direction, price = _design(train_x.loc[y.index])
    new_direction, new_price = _design(predict_x)
    spread_model = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                 StandardScaler(), Ridge(alpha=50))
    price_model = HistGradientBoostingRegressor(max_iter=120, max_leaf_nodes=15,
                                                min_samples_leaf=35, early_stopping=False,
                                                random_state=0)
    # Earlier fits produce paired out-of-sample auction and spread errors.
    boundary = dates[int(len(dates) * .75)]
    earlier = y.index < boundary - pd.Timedelta(days=1)
    calibration = y.index >= boundary
    with threadpool_limits(limits=1):
        spread_model.fit(direction[earlier], y.spread_eur_mwh[earlier])
        price_model.fit(price[earlier], y.day_ahead_price_eur_mwh[earlier])
        spread_error = y.spread_eur_mwh[calibration].to_numpy() - spread_model.predict(direction[calibration])
        da_error = y.day_ahead_price_eur_mwh[calibration].to_numpy() - price_model.predict(price[calibration])
        spread_model.fit(direction, y.spread_eur_mwh)
        price_model.fit(price, y.day_ahead_price_eur_mwh)
        forecast = spread_model.predict(new_direction)
        auction = price_model.predict(new_price)
    # Center the residuals so calibration supplies fill selection, not a seasonal price drift.
    da_error -= np.median(da_error)
    spread_error -= spread_error.mean()
    offsets = np.unique(np.quantile(da_error, [.01, .10, .25, .50, .75, .90, .99]))
    options = []
    for side, sign in (("buy", 1), ("sell", -1)):
        profits = [np.zeros(len(forecast))]
        for offset in offsets:
            fill = sign * (da_error - offset) <= 0
            profits.append(sign * (forecast * fill.mean() + np.mean(spread_error * fill)))
        options.append(np.array(profits))
    # Find the best uncrossed pair, including withdrawal on either side.
    best = np.zeros(len(forecast))
    for b, buy in enumerate(options[0]):
        for s, sell in enumerate(options[1]):
            if b and s and offsets[b - 1] >= offsets[s - 1]:
                continue
            improve = buy + sell > best
            if improve.any():
                best[improve] = (buy + sell)[improve]
                result.loc[improve, "buy_fraction"] = float(bool(b))
                result.loc[improve, "sell_fraction"] = float(bool(s))
                result.loc[improve, "buy_limit"] = auction[improve] + offsets[b - 1] if b else np.nan
                result.loc[improve, "sell_limit"] = auction[improve] + offsets[s - 1] if s else np.nan
    return result
