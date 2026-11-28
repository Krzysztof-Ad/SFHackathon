"""Replay fixed spread policies for hourly Czech DAM delivery. Pass extracted 2022–25 workbooks."""

import sys
from pathlib import Path

import pandas as pd


def hourly_spreads(paths):
    """Return a calendar-day × local delivery-hour table of standard IM VWAP minus DAM in €/MWh."""
    inputs = {"DAM": [], "IM (EUR)": []}
    for path in paths:
        with pd.ExcelFile(path) as book:
            for sheet, frames in inputs.items():
                raw = book.parse(sheet, header=5, usecols=range(10))
                dates = raw.iloc[:, 0]
                if Path(path).suffix == ".xls" and pd.api.types.is_numeric_dtype(dates):
                    dates = pd.to_datetime(dates, unit="D", origin="1899-12-30")
                else:
                    dates = pd.to_datetime(dates, errors="coerce")
                period = pd.to_numeric(raw.iloc[:, 1], errors="coerce")
                if sheet == "DAM":
                    price = raw["Marginal price CZ (EUR/MWh)"]
                    volume = 1.
                else:
                    price = raw.filter(regex="^Weighted average price – (standard|hour) contracts").iloc[:, 0]
                    volume = raw.filter(regex="^Volume – (standard|hour) ").iloc[:, 0]
                data = pd.DataFrame(dict(day=dates, period=period, price=price, volume=volume))
                data = data[data.day.between("2022-01-01", "2025-09-30")].copy()
                quarters = (data.day >= "2024-07-01") & (sheet == "IM (EUR)")
                expected = quarters.map({True: 96, False: 24})
                counts = data.groupby("day").period.transform("nunique")
                midnight = data.day.dt.tz_localize("Europe/Prague")
                next_midnight = (data.day + pd.Timedelta(days=1)).dt.tz_localize("Europe/Prague")
                ordinary = next_midnight - midnight == pd.Timedelta(hours=24)
                data["hour"] = (data.period - 1) // quarters.map({True: 4, False: 1}) + 1
                data = data[ordinary & counts.eq(expected)].copy()
                if data.duplicated(["day", "period"]).any():
                    raise ValueError(f"Duplicate delivery period in {path}, {sheet}")
                price = pd.to_numeric(data.price, errors="coerce")
                volume = pd.to_numeric(data.volume, errors="coerce")
                # A positive-volume constituent with no mark invalidates the entire hour.
                data["invalid"] = volume.gt(0) & price.isna()
                data["value"] = price * volume
                data["volume"] = volume
                hours = data.groupby(["day", "hour"])
                mark = hours.value.sum() / hours.volume.sum().where(lambda x: x > 0)
                frames.append(mark.mask(hours.invalid.any()))
    calendar = pd.date_range("2022-01-01", "2025-09-30")
    dam, im = (pd.concat(frames).unstack().reindex(calendar) for frames in inputs.values())
    return im - dam


def report(spread):
    """Print annual cash and daily-close risk under the four prespecified 1 MW rules."""
    rolling = spread.shift(2).rolling(28, min_periods=20)
    signals = {"Mean": rolling.mean(), "Median": rolling.median(), "Weekly": spread.shift(7)}
    eligible = spread.notna().all(axis=1)
    for signal in signals.values():
        eligible &= signal.notna().all(axis=1)
    print("Eligible dates", spread.index[eligible].min(), spread.index[eligible].max())
    trades = {name: signal.gt(2).astype(int) - signal.lt(-2).astype(int)
              for name, signal in signals.items()}
    mean = signals["Mean"]
    count = pd.concat([mean.gt(2).sum(axis=1), mean.lt(-2).sum(axis=1)], axis=1).min(axis=1).clip(upper=3)
    high = mean.rank(axis=1, method="first", ascending=False).le(count, axis=0)
    low = mean.rank(axis=1, method="first").le(count, axis=0)
    trades["Pairs"] = high.astype(int) - low.astype(int)
    for year in sorted(set(spread.index.year)):
        days = eligible & (spread.index.year == year)
        for name, trade in trades.items():
            orders = trade.loc[days]
            volume = orders.abs().sum(axis=1)
            gross = (orders * spread.loc[days]).sum(axis=1)
            net = gross - 2 * volume
            balance = net.cumsum()
            drawdown = (balance.cummax().clip(lower=0) - balance).max()
            print(year, name, len(net), volume.sum(), *(round(x) for x in
                  (gross.sum(), net.sum(), gross.sum()-10*volume.sum(), drawdown, net.min())))


if __name__ == "__main__":
    report(hourly_spreads(sys.argv[1:]))
