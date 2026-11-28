"""Offline spread-persistence challenger for the hourly day-ahead auction."""

import math

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from sf_hackathon_client import Order
from sfhackathon.strategy import CLEAR, SETTLE, validate_orders

HOUR = pd.Timedelta(hours=1)
SPREAD_CAP = 120.0  # EUR/MWh, applied to forecast inputs and fit targets.
ENTRY_EDGE = 5.0  # Minimum predicted spread and expected edge at a limit, in EUR/MWh.


def regime_features(products: pd.DatetimeIndex, history: pd.DataFrame) -> pd.DataFrame:
    """Return eligible spread means in EUR/MWh from sorted, unique UTC hourly history."""
    spread = (history[SETTLE] - history[CLEAR]).clip(-SPREAD_CAP, SPREAD_CAP)
    same_hour = pd.DataFrame(
        [spread.reindex(products - 24 * lag * HOUR).to_numpy() for lag in range(2, 9)],
        index=range(2, 9),
        columns=products,
    )
    eligible_same_hour = same_hour.mean().where(same_hour.count() >= 4)
    # D−1 11:00 starts the last full hour eligible at the noon gate.
    trailing = spread.rolling("24h", min_periods=24).mean()
    last_hour = products.normalize() - 13 * HOUR
    return pd.DataFrame(
        {"same_hour": eligible_same_hour, "prior_24h": trailing.reindex(last_hour).to_numpy()},
        index=products,
    )


def fit_regime(features: pd.DataFrame, realised_spread: pd.Series) -> LinearRegression:
    """Fit nonnegative persistence weights plus an intercept to eligible training hours."""
    target = realised_spread.reindex(features.index).clip(-SPREAD_CAP, SPREAD_CAP)
    eligible = features.notna().all(axis=1) & target.notna()
    return LinearRegression(positive=True).fit(features.loc[eligible], target.loc[eligible])


def predict_regime(model: LinearRegression, features: pd.DataFrame) -> pd.Series:
    """Forecast hourly settlement minus clearing in EUR/MWh; leave incomplete rows missing."""
    eligible = features.notna().all(axis=1)
    prediction = pd.Series(np.nan, index=features.index, name="spread")
    if eligible.any():
        prediction.loc[eligible] = model.predict(features.loc[eligible])
    return prediction


def regime_orders(
    brief: dict,
    spread: pd.Series,
    *,
    clearing_anchor: pd.Series | None = None,
    volume_mw: float = 1.0,
) -> list[Order]:
    """Quote up to volume_mw per product; skip missing predictions or supplied anchors."""
    products = brief["products"]
    caps = brief["order_constraints"]
    anchors = (
        clearing_anchor.reindex(products).to_numpy(dtype=float, na_value=np.nan)
        if clearing_anchor is not None else np.zeros(len(products))
    )
    forecasts = spread.reindex(products).to_numpy(dtype=float, na_value=np.nan)
    orders = []
    for delivery, forecast, anchor in zip(products, forecasts, anchors, strict=True):
        if not math.isfinite(forecast) or abs(forecast) <= ENTRY_EDGE:
            continue
        buy = forecast > 0.0
        if clearing_anchor is None:
            price = caps["price_cap_eur_mwh" if buy else "price_floor_eur_mwh"]
        elif math.isfinite(anchor):
            price = anchor + forecast - math.copysign(ENTRY_EDGE, forecast)
        else:
            continue
        orders.append(Order(delivery, "buy" if buy else "sell", price, volume_mw))
    return validate_orders(brief, orders)
