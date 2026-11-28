"""Replay ISO New England virtual settlements using hourly zonal SMD workbooks."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from replay_adaptive_strategies import block_interval

ZONES = ("CT", "WCMA")
DOCUMENTS = {year: f"{year}/02" for year in range(2019, 2024)}
DOCUMENTS.update({2024: "100008", 2025: "100020", 2026: "100032"})
SUBMISSION_COST = 0.03
BASE_CLEARING_COST = 1
FROZEN_MODEL = "robust"


def hourly_prices(cache, years):
    """Return two zonal day-by-hour panels in USD/MWh from the selected SMD workbook years."""
    rows = []
    for year in years:
        name = f"{year}_smd_hourly.xlsx"
        file = cache / name
        if not file.exists():
            url = f"https://www.iso-ne.com/static-assets/documents/{DOCUMENTS[year]}/{name}"
            with urlopen(url, timeout=70) as response:
                body = response.read()
            file.write_bytes(body)
        print(name, hashlib.sha256(file.read_bytes()).hexdigest())
        workbook = load_workbook(file, read_only=True, data_only=True)
        for zone in ZONES:
            sheet = workbook[zone]
            header = next(sheet.values)
            da, rt = header.index("DA_LMP"), header.index("RT_LMP")
            for row in sheet.iter_rows(min_row=2, values_only=True):
                day, hour = row[:2]
                if day and str(hour).isdigit() and (year != 2026 or day.month <= 10):
                    rows.append((day, zone, int(hour), row[da], row[rt]))
        workbook.close()

    frame = pd.DataFrame(rows, columns=["day", "zone", "hour", "DA", "RT"])
    dates = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-31", name="day")
    # Exclude both Eastern clock change days, even where the workbook normalizes them to 24 rows.
    offsets = pd.Series([(d + pd.Timedelta(hours=12)).tz_localize("America/New_York").utcoffset()
                         for d in dates], index=dates)
    normal = offsets.eq(offsets.shift(1))
    normal.iloc[0] = True
    labels = pd.MultiIndex.from_product([ZONES, range(1, 25)], names=["zone", "hour"])
    panels = [frame.pivot(index="day", columns=["zone", "hour"], values=key).reindex(
              index=dates, columns=labels).where(normal, axis=0).apply(pd.to_numeric)
              for key in ("DA", "RT")]
    return panels, normal


def features(auction, realtime):
    """Build deterministic daily bid rights and pre-gate priors for each hour ending and zone."""
    spread = realtime - auction
    recent = spread.shift(2)
    roll28 = recent.rolling(28, min_periods=20)
    roll84 = recent.rolling(84, min_periods=60)
    mean28, median28, mean84 = roll28.mean(), roll28.median(), roll84.mean()
    rt_median = realtime.shift(2).rolling(28, min_periods=20).median()
    rt_mean84 = realtime.shift(2).rolling(84, min_periods=60).mean()
    da_prior = auction.shift(1).rolling(4, min_periods=3).mean()
    da_recent = auction.shift(1).rolling(28, min_periods=20).median()
    strength = recent.abs().clip(upper=100).rolling(28, min_periods=20).mean()
    rights = pd.concat([strength[zone].rank(axis=1, ascending=False, method="first").le(12)
                        for zone in ZONES], keys=ZONES, axis=1)
    shape = auction.shape
    fields = {
        "prior DA": auction.shift(1), "DA trend": da_prior - da_recent,
        "DA reference": da_prior, "past RT": realtime.shift(2),
        "RT median": rt_median, "RT mean84": rt_mean84,
        "spread mean28": mean28, "spread median28": median28, "spread mean84": mean84,
        "week lag": recent.shift(5),
    }
    data = pd.DataFrame({key: value.to_numpy().ravel() for key, value in fields.items()})
    hours = np.broadcast_to(auction.columns.get_level_values("hour").to_numpy(), shape)
    data["sin hour"] = np.sin(2 * np.pi * hours.ravel() / 24)
    data["cos hour"] = np.cos(2 * np.pi * hours.ravel() / 24)
    data["WCMA"] = np.broadcast_to(np.repeat([0, 1], 24), shape).ravel()
    data["weekend"] = np.broadcast_to((auction.index.dayofweek >= 5)[:, None], shape).ravel()
    day_of_year = auction.index.dayofyear.to_numpy()
    data["sin season"] = np.repeat(np.sin(2 * np.pi * day_of_year / 365.25), shape[1])
    data["cos season"] = np.repeat(np.cos(2 * np.pi * day_of_year / 365.25), shape[1])
    data["rights"] = rights.to_numpy().ravel()
    data["day"] = auction.index.repeat(shape[1])
    data["zone"] = np.tile(np.repeat(ZONES, 24), shape[0])
    data["HE"] = hours.ravel()
    data["auction"] = auction.to_numpy().ravel()
    data["realtime"] = realtime.to_numpy().ravel()
    data["spread"] = spread.to_numpy().ravel()
    return data


def conditional_center(training, future, kind):
    """Fit hourly RT conditional on DAM and solve for its no-spread bid price in USD/MWh."""
    features = training.columns.difference(["day", "zone", "HE", "rights", "realtime", "spread"])
    train_x = training[features]
    target = training.realtime
    if kind == "robust":
        target = training.auction + training.spread.clip(-80, 80)
    model = make_pipeline(StandardScaler(), Ridge(alpha=20))
    model.fit(train_x, target)
    future_x = future[features].assign(auction=future["DA reference"])
    anchor = model.predict(future_x)
    slope = (model.predict(future_x.assign(auction=future_x.auction + 1)) - anchor).mean()
    slope = np.clip(slope, 0, 0.95)
    center = future_x.auction.to_numpy() + (anchor - future_x.auction) / (1 - slope)
    print("conditional model", kind, "RT response to DA:", round(float(slope), 4))
    return center, 1 - slope


def settle(buy_cap, sell_floor, market, buy_cost, sell_cost, tick=0):
    """Model strict auction fills of 1 MW and return cleared MWh and cash in USD by row."""
    buy_cap = np.floor(np.minimum(buy_cap, 500) * 100) / 100
    sell_floor = np.ceil(np.maximum(sell_floor, -100) * 100) / 100
    buy = np.isfinite(buy_cap) & (buy_cap >= -100)
    sell = np.isfinite(sell_floor) & (sell_floor <= 500)
    filled_buy = buy & (market.auction < buy_cap - tick)
    filled_sell = sell & (market.auction > sell_floor + tick)
    pnl = (filled_buy * (market.spread - buy_cost)
           + filled_sell * (-market.spread - sell_cost) - SUBMISSION_COST * (buy.astype(int) + sell))
    return pd.DataFrame({"cash": pnl, "filled": filled_buy.astype(int) + filled_sell,
                         "submitted": buy.astype(int) + sell}, index=market.index)


def evaluate(training, future, kind, cost_buy=1, cost_sell=1, tick=0):
    """Score model and comparator bids on common budget rights and source observations."""
    market = future[future.rights]
    orders = {}
    for name, signal in [("mean 28", "spread mean28"), ("median 28", "spread median28"),
                         ("mean 84", "spread mean84"), ("week lag", "week lag")]:
        estimate = market[signal]
        orders[name] = (np.where(estimate > BASE_CLEARING_COST, 500, np.nan),
                        np.where(estimate < -BASE_CLEARING_COST, -100, np.nan))
    center, slope = conditional_center(training, market, kind)
    width = (BASE_CLEARING_COST + 1) / slope
    orders["candidate"] = (center - width, center + width)
    for name, center in [("RT median 28 limits", market["RT median"]),
                         ("RT mean 84 limits", market["RT mean84"]),
                         ("prior DA + median limits", market["prior DA"] + market["spread median28"])]:
        orders[name] = (center - 2, center + 2)
    orders["wide buy"] = (500, np.nan)
    orders["wide sell"] = (np.nan, -100)
    orders["flat"] = (np.nan, np.nan)
    result = {}
    for name, (buy, sell) in orders.items():
        cash = settle(np.asarray(buy), np.asarray(sell), market, cost_buy, cost_sell, tick)
        result[name] = cash.assign(day=market.day).groupby("day").sum()
    return pd.concat(result, axis=1)


def report(result):
    """Print aggregate and paired daily results for the frozen evaluation window."""
    cash = result.xs("cash", axis=1, level=1)
    mwh = result.xs("filled", axis=1, level=1).sum()
    submitted = result.xs("submitted", axis=1, level=1).sum()
    cumulative = cash.cumsum()
    table = pd.DataFrame({"net USD": cash.sum(), "cleared": mwh, "submitted": submitted,
                          "net/MWh": cash.sum().div(mwh),
                          "drawdown": (cumulative.cummax().clip(lower=0) - cumulative).max(),
                          "worst day": cash.min()}).round(2)
    print(table.to_string())
    print(cash.groupby(cash.index.to_period("M")).sum().round(2).to_string())
    substantive = cash.drop(columns=["candidate", "wide buy", "wide sell", "flat"])
    totals = substantive.sum()
    best = totals.idxmax()
    median = totals.sort_values().index[len(totals) // 2]
    candidate = cash.candidate.sum()
    print("Best substantive:", best, "signed delta", round(candidate - totals[best], 2))
    print("Median substantive:", median, "signed delta", round(candidate - totals[median], 2),
          "beaten:", int(totals.lt(candidate).sum()), "tied:", int(totals.eq(candidate).sum()))
    for other in (best, median):
        difference = cash.candidate - cash[other]
        if any((difference.index[i + 6] - difference.index[i]).days == 6
               for i in range(len(difference) - 6)):
            print(other, "daily advantage and block interval USD/day", round(difference.mean(), 2),
                  block_interval(difference).round(2))
    return table


def run(cache, development, regime_stress):
    """Score development, the modern holdouts, or the earlier frozen regime checks."""
    if regime_stress:
        periods = (2019, 2020, 2021, 2022)
        train_through = 2020
        holdouts = [("2021-01-02", "2021-12-31"), ("2022-01-01", "2022-12-31")]
    else:
        periods = (2023, 2024) if development else (2023, 2024, 2025, 2026)
        train_through = 2023 if development else 2024
        holdouts = [("2025-01-02", "2025-12-31"), ("2026-01-01", "2026-10-31")]
    panels, normal = hourly_prices(cache, periods)
    data = features(*panels)
    present = data.dropna()
    # Apply a common complete two-zone day mask to prices and all pre-gate signals.
    counts = present.day.value_counts()
    present = present[present.day.map(counts).eq(48)]
    training = present[present.day.dt.year <= train_through]
    if development:
        future = present[present.day.between("2024-01-02", "2024-12-31")]
        for kind in ("raw", "robust"):
            print("2024 selection, kind", kind, "ordinary/scored",
                  int(normal.loc["2024"].sum()), future.day.nunique())
            report(evaluate(training, future, kind))
    else:
        for start, end in holdouts:
            future = present[present.day.between(start, end)]
            print(start, end, "ordinary/scored", int(normal.loc[f"{start[:4]}-01-01":end].sum()), future.day.nunique())
            for buy, sell, tick in [(1, 1, 0), (3, 3, 0), (7, 7, 0), (3, 5, 1), (5, 3, 1)]:
                print("buy/sell USD/MWh and clearing cushion USD:", buy, sell, tick)
                result = evaluate(training, future, FROZEN_MODEL, buy, sell, tick)
                report(result)
                if start.startswith("2022") and (buy, sell, tick) == (1, 1, 0):
                    cash = result.xs("cash", axis=1, level=1)
                    storm = cash.loc["2022-12-23":"2022-12-27"].sum()
                    print("Winter Storm Elliott, USD:")
                    print(pd.DataFrame({"storm": storm, "rest of year": cash.sum() - storm}).round(2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--regime-stress", action="store_true")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    run(args.cache, args.development, args.regime_stress)
