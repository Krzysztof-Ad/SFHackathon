"""Freeze a one-day spread portfolio from dated OTE tables, or score its locked orders."""

import argparse
import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import pandas as pd
from bs4 import BeautifulSoup

from replay_adaptive_strategies import neutral_pairs


def daily_cents(cache, day, market, field):
    """Read a complete ordinary Prague day's 96 published quarter prices in euro cents/MWh."""
    path = cache / f"{market}-{day}.html"
    if path.exists():
        raw = path.read_bytes()
    else:
        url = f"https://www.ote-cr.cz/en/short-term-markets/electricity/{market}?date={day}"
        with urlopen(url, timeout=30) as response:
            raw = response.read()
    page = BeautifulSoup(raw, "html.parser")
    if not any(day.strftime("%d.%m.%Y") in h.get_text(" ", strip=True) for h in page.select("h1,h2,h3")):
        raise ValueError(f"Delivery date unconfirmed in {path.name}")
    for table in page.select("table"):
        rows = table.select("tr")
        headers = [cell.get_text(" ", strip=True) for cell in rows[0].select("th,td")]
        if field not in headers:
            continue
        result = {}
        for row in rows[1:]:
            cells = [cell.get_text("", strip=True) for cell in row.select("td,th")]
            if cells and re.match(r"^\d{2}:\d{2}-", cells[0]):
                hour = cells[0][:5]
                if hour in result:
                    raise ValueError("Repeated local hour; this paper replay covers ordinary days only")
                result[hour] = int(Decimal(cells[headers.index(field)].replace(" ", "").replace(",", ".")) * 100)
        if len(result) == 96:
            if not path.exists():
                path.write_bytes(raw)
            return result
    raise ValueError(f"Missing complete {field} for {day}")


def spreads(cache, day):
    """Return the published continuous standard-contract VWAP minus auction in cents/MWh by Prague start."""
    auction = daily_cents(cache, day, "day-ahead-market", "15min price (EUR/MWh)")
    intraday = daily_cents(cache, day, "intra-day-market", "Weighted average of the prices (EUR/MWh)")
    return {t: intraday[t] - auction[t] for t in sorted(auction)}


def freeze(cache, day):
    """Return paper orders for delivery date using 28 completed ordinary delivery days D−30 through D−3."""
    dates = [day - timedelta(days=i) for i in range(30, 2, -1)]
    history = {str(d): spreads(cache, d) for d in dates}
    frame = pd.DataFrame.from_dict(history, orient="index").sort_index(axis=1)
    forecast = frame.mean().div(100).to_frame().T
    sides = neutral_pairs(forecast, 2).iloc[0]
    digest = hashlib.sha256(json.dumps(history, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"delivery_date": str(day), "timezone": "Europe/Prague", "first_input": str(dates[0]),
            "last_input": str(dates[-1]), "input_spreads_sha256": digest,
            "orders": [{"start": t, "signed_mwh": int(sides[t]), "forecast_eur_mwh": round(forecast.at[0,t], 4)}
                       for t in sides.index if sides[t] != 0]}


def score(cache, record):
    """Settle only the frozen orders against published DA and continuous marks after delivery."""
    day = date.fromisoformat(record["delivery_date"])
    if datetime.now(ZoneInfo("Europe/Prague")).date() <= day:
        raise ValueError("Settlement requires a completed delivery day")
    actual = spreads(cache, day)
    legs = record["orders"]
    gross = sum(order["signed_mwh"] * actual[order["start"]] for order in legs) / 100
    volume = sum(abs(order["signed_mwh"]) for order in legs)
    return {"delivery_date": str(day), "mwh": volume, "gross_eur": gross,
            "net_2_eur": round(gross - 2 * volume, 2), "net_10_eur": round(gross - 10 * volume, 2)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--freeze", type=date.fromisoformat, metavar="DELIVERY_DATE")
    action.add_argument("--score", type=Path, metavar="FROZEN_JSON")
    parser.add_argument("--cache", type=Path, required=True, help="Directory for dated public OTE HTML pages")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    if args.freeze:
        result = freeze(args.cache, args.freeze)
        result["generated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    else:
        result = score(args.cache, json.loads(args.score.read_text()))
    print(json.dumps(result, indent=2))
