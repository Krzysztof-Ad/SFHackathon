"""Read OMIE local IDA prices and volumes and apply the frozen two-auction rule."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path
import re
from threading import local
from time import sleep

import numpy as np
import pandas as pd
import requests

from replay_late_auctions import design, replay, report


BASE = "https://www.omie.es/en/"
PRICE = "marginalpibc"
VOLUME = "pibci_stot"
sessions = local()


def fetch(cache, key, url):
    """Read cached source bytes or download an OMIE public listing or report, retrying transient errors."""
    file = cache / key
    if not file.exists():
        if not hasattr(sessions, "http"):
            sessions.http = requests.Session()
        for attempt in range(4):
            try:
                response = sessions.http.get(url, timeout=45)
                response.raise_for_status()
                payload = response.content
                if not payload or (key.endswith(".html") != (b"<html" in payload[:2000].lower())):
                    raise ValueError(f"Unexpected content for {key}")
                temp = file.with_suffix(file.suffix + ".part")
                temp.write_bytes(payload)
                temp.replace(file)
                break
            except (requests.RequestException, ValueError):
                if attempt == 3:
                    raise
                sleep(2 ** attempt)
    return file.read_bytes()


def listing(cache, kind):
    """Map delivery day/session to the latest numbered file version exposed by the public directory."""
    raw = fetch(cache, kind+".html", BASE+"file-access-list?realdir="+kind)
    pattern = rf'filename=({kind}_(\d{{8}})(0[1-3])\.(\d+))'
    versions = {}
    for filename, date_str, auction, version in re.findall(pattern, unescape(raw.decode())):
        key = (date_str, int(auction))
        if key not in versions or int(version) > versions[key][0]:
            versions[key] = (int(version), filename)
    if not versions:
        raise ValueError(f"No daily files in listing for {kind}")
    return {k: value[1] for k, value in versions.items()}


def local_mwh(payload):
    """Sum local purchase/sale MW by quarter in each area and return their MWh magnitudes."""
    rows = [line.split(";") for line in payload.decode("latin1").splitlines()]
    header = next(row for row in rows if row[:2] == ["Total", "Pais"])
    slots = {i: (int(m[1])-1)*4 + int(m[2]) for i, cell in enumerate(header)
             if (m := re.fullmatch(r'H(\d+)Q([1-4])', cell.strip()))}
    depths = {}
    for row in rows:
        if len(row) < 3 or row[1] not in ("ES","PT") or not row[0].startswith(("C -", "V -")):
            continue
        side = row[0][0]
        for i, slot in slots.items():
            raw = row[i].strip().replace(".", "").replace(",", ".")
            key = row[1], slot, side
            depths[key] = depths.get(key, 0.) + abs(float(raw or 0)) / 4
    if not depths or 49 not in slots.values():
        raise ValueError("Missing local MW fields in OMIE volume report")
    return depths


def run(cache):
    """Cache published files for the fixed windows, then print coverage, coupling and policy scores."""
    cache.mkdir(parents=True, exist_ok=True)
    lists = {kind: listing(cache, kind) for kind in (PRICE,VOLUME)}
    days = [d for d in pd.date_range("2025-10-09", "2026-11-27")
            if (d.tz_localize("Europe/Madrid")+timedelta(days=1)).hour == 0]
    def load(day):
        stamp = day.strftime("%Y%m%d")
        records, missing = [], []
        for auction in (1,2,3):
            def payload(kind):
                name = lists[kind].get((stamp, auction))
                if name is None:
                    missing.append((day.date(), auction, kind))
                    return None
                return fetch(cache, name, BASE+f"file-download?parents={kind}&filename={name}")
            prices = payload(PRICE)
            if prices is None:
                continue
            depth = {}
            if auction >= 2 and day.year >= 2026:
                volume = payload(VOLUME)
                if volume is not None:
                    depth = local_mwh(volume)
            for line in prices.decode("latin1").splitlines():
                if not line[:4].isdigit():
                    continue
                y, mo, d, slot, pt, es = line.split(";")[:6]
                if datetime(int(y),int(mo),int(d)).date() != day.date():
                    continue
                q = int(slot)
                for area, price in (("ES",es),("PT",pt)):
                    if price.strip():
                        records.append((area, day, q, f"IDA{auction}", float(price),
                                        depth.get((area,q,"C"), np.nan), depth.get((area,q,"V"), np.nan)))
        return records, missing
    all_rows = []
    with ThreadPoolExecutor(max_workers=8) as workers:
        for records, missing in workers.map(load, days):
            all_rows.extend(records)
            if missing:
                print("Absent from OMIE listing:", missing, flush=True)
    dataset = pd.DataFrame(all_rows, columns=["area","day","slot","auction","price","buy","sell"])
    for name, group in dataset.groupby("area"):
        frame = design(group.iloc[:,1:].itertuples(index=False, name=None))
        scores = replay(frame,"2026-01-01","2026-11-27")
        for start, end in (("2026-01-01","2026-10-31"),("2026-11-01","2026-11-27")):
            selected = frame[frame.day.between(start,end)]
            print(name, "eligible days/quarters, IDA2 and IDA3 price coverage:",
                  selected.day.nunique(), len(selected), selected.price_IDA2.count(), selected.price_IDA3.count())
            report(scores,start,end)
    prices = dataset[dataset.slot>=49].pivot(index=["day","slot","auction"], columns="area", values="price")
    for start, end in (("2026-01-01","2026-10-31"),("2026-11-01","2026-11-27")):
        paired = prices.loc[start:end].dropna()
        print("Across areas, identical prices, count by auction", start,
              paired.ES.eq(paired.PT).groupby(level="auction").agg(["sum","count"]).to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    run(parser.parse_args().cache)
