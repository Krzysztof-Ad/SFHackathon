"""Build Spanish and Portuguese native-quarter panels from OMIE, then apply the frozen Slovak replay."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import html
import json
from pathlib import Path
import re
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import pandas as pd

from replay_external_spreads import END, START, WARMUP, evaluate

ZONES = ["ES", "PT"]
BASE = "https://www.omie.es"
END_REPLICATION = "2026-11-27"


def cached(cache, name, url):
    """Read raw OMIE response bytes, cache on success and return None for missing downloads."""
    path = cache / name
    if path.exists():
        return path.read_bytes()
    for attempt in range(4):
        try:
            with urlopen(url, timeout=40) as response:
                raw = response.read()
            path.write_bytes(raw)
            return raw
        except HTTPError as error:
            if error.code == 404:
                return None
            if attempt == 3:
                raise
        except (TimeoutError, URLError):
            if attempt == 3:
                raise
        sleep(2**attempt)


def file_rows(cache, kind, day):
    """Read first-release dated prices, falling back to OMIE's monthly archive when present."""
    name = f"{kind}_{day:%Y%m%d}.1"
    url = f"{BASE}/es/file-download?parents={kind}&filename="
    raw = cached(cache, name, url+name)
    if raw is None:
        archive = f"{kind}_{day:%Y%m}.zip"
        if not (cache / archive).exists():
            cached(cache, archive, url+archive)
        if not (cache / archive).exists():
            return []
        with ZipFile(cache / archive) as monthly:
            match = [n for n in monthly.namelist() if Path(n).name.lower() == name]
            if not match:
                return []
            raw = monthly.read(match[0])
    result = []
    columns = [4, 5] if kind == "marginalpdbc" else None
    for line in raw.decode("latin1").splitlines():
        fields = line.strip().split(";")
        if fields[0] == "Año":
            columns = [fields.index(label+zone) for label in ("Máximo", "Mínimo", "Medio") for zone in ZONES]
        if fields[0].isdigit():
            if columns is None:
                raise ValueError(f"Missing continuous price headers in {name}")
            if list(map(int, fields[:3])) != [day.year, day.month, day.day]:
                raise ValueError(f"Unexpected date in {name}")
            prices = []
            for j in columns:
                value = fields[j].strip()
                if "," in value:
                    value = value.replace(".", "").replace(",", ".")
                prices.append(float(value) if value else np.nan)
            result.append([int(fields[3]), *prices])
    if not result:
        raise ValueError(f"Unrecognized OMIE report {name}")
    return result


def volume_flags(cache, day, zone):
    """Return positive matched MW on either zonal side per contract, or missing on unavailable days."""
    system = ZONES.index(zone)+1
    url = (f"{BASE}/en/market-results/daily/continuous-intradaily-market/volume-per-contract"
           f"?scope=daily&date={day:%Y-%m-%d}&system={system}")
    raw = cached(cache, f"volume-{zone}-{day:%Y%m%d}.html", url)
    if raw is None:
        return np.zeros(96, dtype=bool)
    page = raw.decode()
    if not re.search(fr'<option value="{system}" selected="selected">', page):
        raise ValueError(f"Unexpected zone on {day}, {zone}")
    plots = re.findall("data-chart='([^']+)'", page)
    if not plots:
        return np.zeros(96, dtype=bool)
    chart = json.loads(html.unescape(plots[0]))
    if isinstance(chart, str):
        chart = json.loads(chart)
    quarters = [f"H{h}Q{q}" for h in range(1, 25) for q in range(1, 5)]
    if chart["xAxis"]["categories"] != quarters:
        raise ValueError(f"Unexpected contract labels on {day}, {zone}")
    series = chart["series"]
    if len(series) != 2 or any(len(s["data"]) != 96 for s in series):
        raise ValueError(f"Incomplete volume data on {day}, {zone}")
    return (np.asarray([s["data"] for s in series], dtype=float) > 0).any(axis=0)


def read_day(cache, day):
    """Return two 96×2 price matrices (ES, PT), masking absent marks and clock changes."""
    auction = np.full((96, 2), np.nan)
    intra = auction.copy()
    if (day + pd.Timedelta(days=1)).tz_localize("Europe/Madrid") - day.tz_localize("Europe/Madrid") != pd.Timedelta(days=1):
        return auction, intra
    da = np.asarray(file_rows(cache, "marginalpdbc", day))
    im = np.asarray(file_rows(cache, "precios_pibcic", day))
    for values, kind in [(da, "auction"), (im, "continuous")]:
        if len(values) and not np.array_equal(values[:, 0], np.arange(1, 97)):
            raise ValueError(f"Unexpected ordinary-day {kind} period sequence on {day}")
    if len(da):
        auction[:] = da[:, [2, 1]]
    if len(im):
        for i, zone in enumerate(ZONES):
            high, low, mean = im[:, [1+i, 3+i, 5+i]].T
            valid = np.isfinite(high) & np.isfinite(low) & np.isfinite(mean)
            if ((low[valid] > mean[valid]+.011) | (mean[valid] > high[valid]+.011)).any():
                raise ValueError(f"Mean outside traded range on {day}, {zone}")
            ambiguous = (high == 0) & (low == 0) & (mean == 0)
            if ambiguous.any():
                valid &= ~ambiguous | volume_flags(cache, day, zone)
            intra[:, i] = np.where(valid, mean, np.nan)
    return auction, intra


def run(cache, start, end):
    """Replay both delivery zones independently using the original horizon's fixed controls and costs."""
    days = pd.date_range(WARMUP, end, name="day")
    cache.mkdir(parents=True, exist_ok=True)
    # Prime each potentially shared monthly fallback serially before daily parallel reads.
    for month in pd.date_range(WARMUP, end, freq="MS"):
        for kind in ["marginalpdbc", "precios_pibcic"]:
            file_rows(cache, kind, month)
    with ThreadPoolExecutor(max_workers=6) as workers:
        values = np.asarray(list(workers.map(lambda d: read_day(cache, d), days)))
    for i, zone in enumerate(ZONES):
        panels = [pd.DataFrame(values[:, k, :, i], index=days, columns=range(1, 97)) for k in (0,1)]
        print(zone, "SHA256 of analysis prices (CSV)", *[hashlib.sha256(p.to_csv().encode()).hexdigest() for p in panels])
        evaluate(*panels, start=start, end=end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--november-replication", action="store_true")
    args = parser.parse_args()
    run(args.cache, "2026-11-01" if args.november_replication else START,
        END_REPLICATION if args.november_replication else END)
