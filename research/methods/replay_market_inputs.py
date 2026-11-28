"""Replay prior-day domestic volume and German price signals on matched Czech quarters."""

import json
import sys
from datetime import datetime

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from replay_spread_models import observations, price_panels


def prior_inputs(paths, german_prices):
    """Align prior delivery day's auction results to each Czech local delivery quarter."""
    with open(german_prices) as source:
        data = json.load(source)
    times = pd.to_datetime(data["unix_seconds"], unit="s", utc=True).tz_convert("Europe/Prague")
    local = times.tz_localize(None)
    german = pd.Series(data["price"], index=local)
    # Clock-change source days are already excluded by the baseline's D−1 price requirement.
    german = german[~german.index.duplicated(keep=False)]
    records = []
    for path in paths:
        workbook = load_workbook(path, read_only=True, data_only=True)
        for row in workbook["DAM"].iter_rows(min_row=7, max_col=8, values_only=True):
            day, quarter, _, price, volume, _, _, balance = row
            if isinstance(day, datetime) and datetime(2025, 10, 1) <= day <= datetime(2026, 11, 25):
                records.append((day, quarter, price, volume, balance))
        workbook.close()
    rows = pd.DataFrame(records, columns=["day", "period", "cz", "volume", "balance"])
    delivery = rows.day + pd.to_timedelta((rows.period - 1) * 15, unit="min")
    rows["basis"] = german.reindex(delivery).to_numpy() - rows.cz
    rows["day"] += pd.Timedelta(days=1)
    return rows.drop(columns="cz")


def run(paths, german_prices, weather_path=None):
    """Fit price and augmented models monthly and print turnover, MAE and net euro scores."""
    rows = observations(*price_panels(paths))
    base = list(rows.columns.difference(["day", "spread", "auction", "intraday"]))
    rows = rows.merge(prior_inputs(paths, german_prices), on=["day", "period"], validate="one_to_one")
    rows = rows.dropna()
    models = {"ridge": [], "German basis": ["basis"], "CZ quantities": ["volume", "balance"],
              "combined": ["basis", "volume", "balance"]}
    if weather_path:
        with open(weather_path) as source:
            weather = pd.DataFrame(json.load(source)["hourly"])
        utc = pd.to_datetime(weather.pop("time"), unit="s", utc=True)
        weather.index = utc.dt.tz_convert("Europe/Prague").dt.tz_localize(None)
        weather = weather[~weather.index.duplicated(keep=False)]
        hour = rows.day + pd.to_timedelta((rows.period - 1) // 4, unit="h")
        rows = rows.join(weather, on=hour).dropna()
        models = {"ridge": [], "Prague weather": list(weather.columns)}
    forecasts = []
    for start in pd.date_range("2026-01-01", "2026-11-01", freq="MS"):
        train = rows[rows.day <= start - pd.Timedelta(days=2)]
        test = rows[(rows.day >= start) & (rows.day < start + pd.offsets.MonthBegin(1))].copy()
        for name, extra in models.items():
            model = make_pipeline(StandardScaler(), Ridge(alpha=10))
            model.fit(train[base + extra], train.spread)
            test[name] = model.predict(test[base + extra])
        forecasts.append(test)
    forecasts = pd.concat(forecasts)
    for first, last in [(1, 7), (8, 10), (11, 11)]:
        test = forecasts[forecasts.day.dt.month.between(first, last)]
        print(first, last, test.day.nunique(), len(test))
        for name in ["slot_mean", *models]:
            forecast = test[name]
            side = np.sign(forecast).where(forecast.abs() > 2, 0)
            gross = side * test.spread
            net = gross - 2 * side.abs()
            print(name, round((forecast - test.spread).abs().mean(), 2), int(side.abs().sum()),
                  round(net.sum()), round((gross - 10 * side.abs()).sum()),
                  round(net.groupby(test.day).sum().min()))


if __name__ == "__main__":
    run(sys.argv[1:3], *sys.argv[3:])
