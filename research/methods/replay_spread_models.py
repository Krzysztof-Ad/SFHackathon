"""Replay price-only Czech auction policies. Pass the two extracted OTE XLSX files."""

import sys
from datetime import datetime

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from sklearn.base import clone
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def price_panels(paths):
    """Read Czech EUR/MWh prices into date-by-quarter panels, omitting clock-change days."""
    records = []
    for path in paths:
        workbook = load_workbook(path, read_only=True, data_only=True)
        for sheet, column, kind in [("DAM", 4, "auction"), ("IM (EUR)", 10, "intraday")]:
            for row in workbook[sheet].iter_rows(min_row=7, max_col=column, values_only=True):
                day, period = row[:2]
                if isinstance(day, datetime) and datetime(2025, 10, 1) <= day <= datetime(2026, 11, 25):
                    records.append((day, period, kind, row[column - 1]))
        workbook.close()
    prices = pd.DataFrame(records, columns=["day", "period", "kind", "price"])
    days = pd.date_range("2025-10-01", "2026-11-25", name="day")
    panels = {}
    for kind, group in prices.groupby("kind"):
        panel = group.pivot(index="day", columns="period", values="price")
        ordinary = group.groupby("day").period.nunique().eq(96)
        panels[kind] = panel.loc[ordinary, range(1, 97)].reindex(days).apply(pd.to_numeric)
    return panels["auction"], panels["intraday"]


def observations(auction, intraday):
    """Build features available by noon D−1 and the later index-minus-auction target."""
    spread = intraday - auction
    panels = {
        "spread": spread, "auction": auction, "intraday": intraday,
        "prior_auction": auction.shift(1), "spread_2d": spread.shift(2),
        "spread_7d": spread.shift(7), "slot_mean": spread.shift(2).rolling(28, min_periods=20).mean(),
    }
    rows = pd.concat({key: panel.stack() for key, panel in panels.items()}, axis=1).dropna().reset_index()
    angle = 2 * np.pi * (rows.period - 1) / 96
    for harmonic in (1, 2, 3):
        rows[f"sin{harmonic}"] = np.sin(harmonic * angle)
        rows[f"cos{harmonic}"] = np.cos(harmonic * angle)
    rows["weekend"] = (rows.day.dt.dayofweek >= 5).astype(int)
    return rows


def forecast(rows, first_month, last_month):
    """Predict delivery quarters in an inclusive range of months, refitting at each month's gate."""
    features = rows.columns.difference(["day", "spread", "auction", "intraday"])
    predictions = []
    for start in pd.date_range(first_month, last_month, freq="MS"):
        train = rows[rows.day <= start - pd.Timedelta(days=2)]
        test = rows[(rows.day >= start) & (rows.day < start + pd.offsets.MonthBegin(1))]
        output = test[["day", "period", "auction", "intraday", "spread"]].copy()
        output["week_lag"] = test.spread_7d
        output["slot_mean"] = test.slot_mean
        models = {
            "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10)),
            "trees": HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=15,
                        min_samples_leaf=40, learning_rate=0.05, early_stopping=False, random_state=17),
            "neural": TransformedTargetRegressor(
                regressor=make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(32, 16),
                    max_iter=60, batch_size=256, alpha=0.01, random_state=17)),
                transformer=StandardScaler()),
        }
        # Follow-up sensitivity after the capped MLP reached 60 epochs in each fit.
        models["neural_long"] = clone(models["neural"]).set_params(
            regressor__mlpregressor__max_iter=240)
        for name, model in models.items():
            model.fit(train[features], train.spread)
            output[name] = model.predict(test[features])
        predictions.append(output)
        print(start.date(), "train/test quarters", len(train), len(test))
    return pd.concat(predictions, ignore_index=True)


def score(result):
    """Print forecast error and cash under a fixed €2/MWh hurdle and stress costs."""
    y = result.spread
    daily_scores = {}
    for name in ["flat", "buy", "sell", "week_lag", "slot_mean", "ridge", "trees", "neural", "neural_long"]:
        if name in ("flat", "buy", "sell"):
            position = pd.Series({"flat": 0, "buy": 1, "sell": -1}[name], index=y.index)
            mae = y.abs().mean() if name == "flat" else float("nan")
        else:
            estimate = result[name]
            position = np.sign(estimate).where(estimate.abs() > 2, 0)
            mae = (estimate - y).abs().mean()
        gross = position * y
        net = gross - 2 * position.abs()
        daily = net.groupby(result.day).sum()
        daily_scores[name] = daily
        monthly = net.groupby(result.day.dt.month).sum().round().astype(int).tolist()
        print(name, "MAE/MWh", round(mae, 2), "MWh", int(position.abs().sum()),
              "gross/net2/net10 EUR", *(round((gross - c * position.abs()).sum()) for c in (0, 2, 10)),
              "monthly net2", monthly, "worst day", round(daily.min()))

    comparison = pd.DataFrame(daily_scores).sub(daily_scores["slot_mean"], axis=0)
    print("Days with higher net2 than slot mean:", comparison.gt(0).sum().to_dict())
    # Sample whole, contiguous weeks so neighboring delivery days share their observed shocks.
    premium = -comparison["ridge"]
    blocks = np.array([premium.iloc[i:i + 7].to_numpy() for i in range(len(premium) - 6)
                       if (premium.index[i + 6] - premium.index[i]).days == 6])
    rng = np.random.default_rng(17)
    choices = rng.integers(len(blocks), size=(10000, (len(premium) + 6) // 7))
    draws = blocks[choices].reshape(len(choices), -1)[:, :len(premium)].mean(axis=1)
    print("Slot mean minus ridge EUR/day, observed and 7-day block bootstrap percentiles:",
          round(premium.mean(), 2), np.quantile(draws, [0.025, 0.975]).round(2))
    print("DA/ID price correlation:", result.auction.corr(result.intraday))
    print("Observed price and spread quantiles:")
    print(result[["auction", "intraday", "spread"]].quantile([0.01, 0.1, 0.5, 0.9, 0.99]).round(2))
    print("Negative DA or ID price counts (each series):", (result[["auction", "intraday"]] < 0).sum().to_dict())
    groups = pd.cut(result.period, [0, 24, 48, 72, 96],
                    labels=["00-06", "06-12", "12-18", "18-24"])
    print(result.groupby(groups, observed=True)[["auction", "intraday", "spread"]].mean().round(2))
    print("Mean spread by quarter within hour:", y.groupby((result.period - 1) % 4).mean().round(2).to_dict())


if __name__ == "__main__":
    auction, intraday = price_panels(sys.argv[1:])
    rows = observations(auction, intraday)
    for label, first, last in [("Primary", "2026-08-01", "2026-10-01"),
                               ("November follow-up", "2026-11-01", "2026-11-01")]:
        result = forecast(rows, first, last)
        print(label, "scored delivery days:", result.day.nunique())
        score(result)
