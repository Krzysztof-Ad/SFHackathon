"""Price-contingent orders learned from released zero-team auction outcomes."""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits


def _features(x):
    """Construct auction and balancing predictors from the UTC gate panel."""
    outlook = pd.DataFrame(index=x.index)
    for tech in ("load", "solar", "wind"):
        outlook[tech] = x.filter(regex=rf"^{tech}_forecaster_").mean(axis=1)
    outlook["net"] = outlook.load - outlook.solar - outlook.wind
    outlook["thermal"] = x.thermal_announced_mw
    outlook["headroom"] = outlook.thermal - outlook.net
    outlook["hour"] = x.index.hour
    outlook["weekend"] = (x.index.dayofweek >= 5).astype(float)
    auction = outlook.join(x[["gas", "coal", "co2"]])
    balance = outlook[["hour", "weekend", "solar", "wind"]].join(
        x.filter(regex=r"^(rev_(load|solar|wind)_(9|17)$|recent_.*_error$)")
    )
    return auction, balance


def _fit(x, y, leaves):
    return HistGradientBoostingRegressor(
        max_iter=110, learning_rate=0.09, max_leaf_nodes=leaves,
        min_samples_leaf=45, l2_regularization=15, early_stopping=False,
        random_state=42,
    ).fit(x, y)


@threadpool_limits.wrap(limits=2)
def orders(train_x, train_y, predict_x):
    """Fit to released prices and return hourly limits in EUR/MWh and fractions of side caps."""
    labels = train_y.reindex(train_x.index)
    valid = labels[["day_ahead_price_eur_mwh", "realised_price_eur_mwh"]].notna().all(axis=1)
    auction, balance = _features(train_x.loc[valid])
    future_auction, future_balance = _features(predict_x)
    da = labels.loc[valid, "day_ahead_price_eur_mwh"]
    spread = labels.loc[valid, "realised_price_eur_mwh"] - da
    book = pd.DataFrame(index=predict_x.index, columns=["buy_limit", "sell_limit"], dtype=float)
    book[["buy_fraction", "sell_fraction"]] = 0.
    if len(da) < 240 or book.empty:
        return book

    # Cross-fit by whole weeks so spread training sees realistic auction surprises.
    weeks = (auction.index.asi8 // pd.Timedelta(days=7).value) % 3
    if len(np.unique(weeks)) < 2:
        return book
    surprises = np.empty(len(da))
    for fold in np.unique(weeks):
        hold = weeks == fold
        predictor = _fit(auction.loc[~hold], da.loc[~hold], 23)
        surprises[hold] = da.loc[hold] - predictor.predict(auction.loc[hold])
    center = _fit(auction, da, 23).predict(future_auction)
    balance["surprise"] = surprises
    balance["auction_price"] = da
    edge = _fit(balance, spread, 11)

    # Quantile quadrature gives equally weighted prices including tail fills.
    quantiles = (np.arange(31) + 0.5) / 31
    residuals = np.quantile(surprises, quantiles)
    prices = center[:, None] + residuals
    scenarios = future_balance.iloc[np.repeat(np.arange(len(center)), len(residuals))].copy()
    scenarios["surprise"] = np.tile(residuals, len(center))
    scenarios["auction_price"] = prices.ravel()
    spreads = edge.predict(scenarios).reshape(prices.shape)

    # A buy fills a prefix of prices and a sale fills a disjoint suffix.
    # Choose both boundaries jointly, including the option of leaving either side empty.
    hurdle = 3.
    zeros = np.zeros((len(book), 1))
    buy = np.column_stack([zeros, np.cumsum(spreads - hurdle, axis=1)])
    sell = np.column_stack([np.cumsum((-spreads - hurdle)[:, ::-1], axis=1)[:, ::-1], zeros])
    for i, (b, s, p) in enumerate(zip(buy, sell, prices)):
        split = np.argmax(np.maximum.accumulate(b) + s)
        count = np.argmax(b[:split + 1])
        if count:
            limit = 1200. if count == len(p) else (p[count - 1] + p[count]) / 2
            book.iloc[i, [0, 2]] = [limit, 1.]
        if split < len(p):
            limit = -500. if split == 0 else (p[split - 1] + p[split]) / 2
            if count and limit <= book.iat[i, 0]:
                limit = book.iat[i, 0] + 0.02
            book.iloc[i, [1, 3]] = [limit, 1.]
    return book
