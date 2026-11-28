"""Compare OTE tape exit proxies for a fixed Czech day-ahead neutral basket."""

import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from replay_adaptive_strategies import neutral_pairs
from replay_spread_attribution import hour_pairs, within_hour
from replay_spread_models import price_panels


DATES = [date(2026, month, day) for month in range(1, 12) for day in (7, 14, 21)]
WINDOWS = {"lifetime": None, "90–30": (90, 30), "30–5": (30, 5), "90–5 carry": (90, 5)}


def tape_path(folder, day, download):
    """Return the daily XLSX path, optionally downloading missing tapes from OTE."""
    target = folder / f"{day}.xlsx"
    if download and not target.exists():
        folder.mkdir(parents=True, exist_ok=True)
        url = (f"https://www.ote-cr.cz/pubweb/attachments/27/{day:%Y/month%m/day%d}/"
               f"IM_STANDARD_TRADE_{day:%d_%m_%Y}_EN.xlsx")
        partial = target.with_suffix(".part")
        urlretrieve(url, partial)
        partial.replace(target)
    return target


def contract_time(label):
    """Decode an OTE local contract boundary, including end-of-day 24:00."""
    return datetime.strptime(label.replace("24:00", "00:00"), "%Y%m%d %H:%M") + timedelta(
        days=int(label.endswith("24:00")))


def read_tape(path, day):
    """Collect native prints by quarter and hourly-plus-quarter cash and MWh by quarter."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    native = defaultdict(list)
    combined = np.zeros((96, 2))
    contracts = {}
    for label, _, _, _, _, mwh, price, _, when in workbook.active.iter_rows(min_row=7, values_only=True):
        if not isinstance(label, str) or not label.startswith(day.strftime("%Y%m%d ")):
            continue
        if label not in contracts:
            start, end = map(contract_time, label.split("-"))
            size = int((end - start).total_seconds() / 900)
            if size not in (1, 4):
                raise ValueError(label)
            contracts[label] = (start, start.hour * 4 + start.minute // 15, size)
        start, quarter, size = contracts[label]
        combined[quarter:quarter + size, 0] += mwh / size
        combined[quarter:quarter + size, 1] += price * mwh / size
        if size == 1:
            native[quarter].append(((start - when).total_seconds(), mwh, price))
    workbook.close()
    return native, combined


def exit_prices(prints, bounds):
    """Return window VWAP, allocated MWh and allocated euros, prorating same-second prints."""
    seconds = defaultdict(lambda: [0., 0.])
    for lead, mwh, price in prints:
        if bounds is None or bounds[1] * 60 < lead <= bounds[0] * 60:
            seconds[lead][0] += mwh
            seconds[lead][1] += mwh * price
    volume = sum(v for v, _ in seconds.values())
    cash = sum(c for _, c in seconds.values())
    filled = proceeds = 0.
    for lead in sorted(seconds, reverse=True):
        mwh, value = seconds[lead]
        take = min(1 - filled, .1 * mwh)
        proceeds += take * value / mwh
        filled += take
        if filled >= 1:
            break
    return cash / volume if volume else np.nan, filled, proceeds


def replay(paths, folder, download):
    """Score matched basket legs and audit reconstructed official prices on all quarters."""
    auction, index = price_panels(paths)
    daily_pairs = neutral_pairs((index - auction).shift(2).rolling(28, min_periods=20).mean(), 2)
    signal = -within_hour(auction).shift(2).rolling(28, min_periods=20).mean()
    hourly_pairs = pd.DataFrame(hour_pairs(signal.to_numpy().reshape(-1, 24, 4), 2).reshape(-1, 96),
                                index=signal.index, columns=signal.columns)
    policies = {"daily pairs": daily_pairs, "DA shape hour pairs": hourly_pairs}
    rows, errors, matched = [], [], []
    for day in DATES:
        path = tape_path(folder, day, download)
        key = pd.Timestamp(day)
        if not path.exists() or not (index.loc[key].notna() & auction.loc[key].notna()).all():
            print("Missing tape or official day:", day)
            continue
        native, combined = read_tape(path, day)
        if not combined[:, 0].any():
            raise ValueError(f"No prints parsed for {day}")
        matched.append(day)
        day_errors = []
        for q, (energy, cash) in enumerate(combined):
            mark = index.loc[key, q + 1]
            if energy:
                day_errors.append(cash / energy - mark)
            signs = {name: panel.loc[key, q + 1] for name, panel in policies.items()}
            if not any(signs.values()):
                continue
            da = auction.loc[key, q + 1]
            for label, bounds in WINDOWS.items():
                vwap, filled, proceeds = exit_prices(native[q], bounds)
                residual = 1 - filled
                for name, sign in signs.items():
                    if sign:
                        official = sign * (mark - da) - 2
                        net = sign * (proceeds + residual * mark - da) - 2
                        rows.append((name, day, q + 1, label, sign, official, sign * (vwap - da) - 2,
                                     filled, net, net - 10 * residual, net - 50 * residual))
        errors.extend(day_errors)
        mismatches = np.abs(day_errors) > .00501
        if mismatches.any():
            print("Index mismatches", day, int(mismatches.sum()), "max", np.max(np.abs(day_errors)))
    print("Matched dates:", len(matched), matched)
    err = np.abs(errors)
    print("Combined absolute price error: count, within 0.00501, median, max", len(err),
          (err <= .00501).sum(), np.median(err), err.max())
    result = pd.DataFrame(rows, columns=["policy", "day", "period", "window", "side", "official", "vwap",
                                         "filled", "net0", "net10", "net50"])
    for label, group in result.groupby(["policy", "window"], sort=False):
        # A missing window VWAP receives the same zero-adder residual mark as the capped proxy.
        vwap = group.vwap.fillna(group.official)
        daily = group.groupby("day")[["official", "net10"]].sum()
        remaining = len(group) - group.filled.sum()
        print(label, "remaining MWh / break-even adverse EUR per residual MWh", remaining,
              group.net0.sum() / remaining if remaining > 0 else None)
        print(label, "legs/sell DA/no prints/fully allocated/MWh", len(group),
              (group.side < 0).sum(), group.vwap.isna().sum(), (group.filled >= 1-1e-9).sum(),
              round(group.filled.sum(), 3), "official/VWAP/capped0,10,50",
              group.official.sum(), vwap.sum(), group[["net0", "net10", "net50"]].sum().tolist(),
              "daily10 positive/worst/beat official", (daily.net10 > 0).sum(), daily.net10.min(),
              (daily.net10 > daily.official).sum())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbooks", nargs=2)
    parser.add_argument("tape_folder", type=Path)
    parser.add_argument("--download", action="store_true", help="Fetch missing daily workbooks.")
    args = parser.parse_args()
    replay(args.workbooks, args.tape_folder, args.download)
