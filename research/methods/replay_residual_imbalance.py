"""Mark incomplete daily-pair exits at the Czech V0 single imbalance price."""

import argparse
from pathlib import Path

import pandas as pd

from replay_adaptive_strategies import neutral_pairs
from replay_trade_windows import DATES, WINDOWS, exit_prices, price_panels, read_tape, tape_path


def legs(workbooks, folder):
    """Return signed 1 MWh orders with the print allocation and proceeds in EUR for each window."""
    auction, index = price_panels(workbooks)
    positions = neutral_pairs((index - auction).shift(2).rolling(28, min_periods=20).mean(), 2)
    rows = []
    for day in DATES:
        key = pd.Timestamp(day)
        native, _ = read_tape(tape_path(folder, day, False), day)
        for quarter, side in positions.loc[key].items():
            if side:
                for window, bounds in WINDOWS.items():
                    _, filled, proceeds = exit_prices(native[quarter-1], bounds)
                    rows.append((key, quarter, window, side, auction.loc[key, quarter],
                                 index.loc[key, quarter], filled, proceeds))
    return pd.DataFrame(rows, columns=["day", "quarter", "window", "side", "da",
                                      "index", "filled", "proceeds"])


def settlements(folder, fx_file, download):
    """Read each sampled quarter's V0 CZK/MWh price and delivery-day CZK per EUR fixing."""
    from urllib.request import urlretrieve

    fx = pd.read_csv(fx_file, sep="|", usecols=["Date", "1 EUR"])
    fx.index = pd.to_datetime(fx.Date, format="%d.%m.%Y")
    rates = fx["1 EUR"].reindex(pd.to_datetime(DATES), method="ffill")
    rows = []
    for day, rate in rates.items():
        path = folder / f"{day.date()}.xlsx"
        if download and not path.exists():
            folder.mkdir(parents=True, exist_ok=True)
            url = (f"https://www.ote-cr.cz/pubweb/attachments/05_09_12/{day:%Y/month%m/day%d}/"
                   f"Imbalances_{day:%d_%m_%Y}_V0_EN.xlsx")
            partial = path.with_suffix(".part")
            urlretrieve(url, partial)
            partial.replace(path)
        price = pd.read_excel(path, sheet_name="Imbalances V0", header=5, usecols="A,J:K")
        price.columns = ["quarter", "czk", "counter"]
        price["quarter"] = pd.to_numeric(price.quarter, errors="coerce")
        price = price[price.quarter.between(1, 96)]
        if (price.quarter.tolist() != list(range(1, 97)) or price.czk.isna().any()
                or not price.czk.eq(price.counter).all() or not rate > 0):
            raise ValueError(f"Missing quarter, exchange rate or single price on {day.date()}")
        rows.append(price.assign(day=day, fx=rate, eur=price.czk / rate))
    return pd.concat(rows, ignore_index=True)


def report(orders, prices):
    """Print window cash, surplus/shortage MWh, downside and one partial-fill reconciliation."""
    x = orders.merge(prices, on=["day", "quarter"], how="left", validate="many_to_one")
    if x.eur.isna().any():
        raise ValueError("A selected delivery quarter is missing a settlement price")
    residual = x.side * (1 - x.filled)
    x["long"] = residual.clip(lower=0)
    x["short"] = -residual.clip(upper=0)
    x["change"] = residual * (x.eur - x["index"])
    x["net_index"] = x.side * (x.proceeds - x.da) + residual * x["index"] - 2
    x["net_imb"] = x.net_index + x.change
    for window, group in x.groupby("window", sort=False):
        daily = group.groupby("day").net_imb.sum()
        print(window, len(group), group[["long", "short", "net_index", "net_imb", "change"]].sum().round(3).to_dict(),
              "profitable/worst day", (daily > 0).sum(), daily.idxmin().date(), round(daily.min(), 2))
    partial = x[(x.window == "30–5") & x.filled.between(0.001, 0.999) & (x.side < 0)]
    print("First partially closed sale in final window:", partial.iloc[0].to_dict())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbooks", nargs=2)
    parser.add_argument("tapes", type=Path)
    parser.add_argument("imbalance_days", type=Path)
    parser.add_argument("cnb_rates", type=Path)
    parser.add_argument("--download", action="store_true", help="Download missing daily imbalance XLSX files")
    args = parser.parse_args()
    report(legs(args.workbooks, args.tapes), settlements(args.imbalance_days, args.cnb_rates, args.download))
