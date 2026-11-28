"""Freeze the selected side of a V3 ladder from its predeadline native and clearing-price captures."""

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sf_hackathon_client import APIError
from sfhackathon import connect


def decision(paper, forecast):
    """Return frozen UTC-hour choices: tighten buys, tighten sells, or retain native V3."""
    if not pd.DatetimeIndex(pd.to_datetime(paper["delivery"], utc=True)).equals(
        forecast.index
    ):
        raise ValueError("Forecast dates do not match the V3 book")
    books = next(v for k, v in paper["books"].items() if float(k) == 60.0)
    bids, asks, _ = np.asarray(books["V3_native"])
    nearest_bid, nearest_ask = bids.max(axis=1), asks.min(axis=1)
    if not (nearest_bid < nearest_ask).all() or "tight14" not in books:
        raise ValueError("Missing or crossed native ladder")
    return np.select(
        [nearest_bid > forecast.da, nearest_ask < forecast.da],
        ["buy", "sell"],
        default="native",
    ).tolist()


def digest(path):
    """Identify the exact bytes from the two independent capture processes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(client, papers, centers, output, day):
    """Save a prospective local receipt only after a same-round official server check."""
    book = papers / f"ladders-{day}.json"
    src = centers / f"centers-{day}.parquet"
    if not (book.exists() and src.exists() and src.with_suffix(".json").exists()):
        return False
    paper = json.loads(book.read_text())
    proof = json.loads(src.with_suffix(".json").read_text())
    deadline = pd.Timestamp(paper["logged_deadline"])
    if pd.Timestamp.now(tz="UTC") >= deadline:
        return False
    if (
        proof["round_id"] != paper["round_id"]
        or proof["game_id"] != paper["game_id"]
        or pd.Timestamp(proof["deadline"]) != deadline
        or digest(src) != paper["physical_price_sha256"]
        or digest(src) != proof["price_sha256"]
        or pd.Timestamp(proof["server_after_book"]) >= deadline
    ):
        raise ValueError("Mismatched forecasts and accepted V3 book")
    directions = decision(paper, pd.read_parquet(src, columns=["da"]))
    state = client.get_game_status()
    current = state["current_round"]
    if (
        str(current["id"]) != paper["round_id"]
        or current["state"] != "open"
        or pd.Timestamp(state["server_time"]) >= deadline
    ):
        return False
    now = datetime.now(UTC)
    record = {
        "day": str(day),
        "round_id": paper["round_id"],
        "source_book": digest(book),
        "source_forecast": proof["price_sha256"],
        "directions": directions,
        "server": str(state["server_time"]),
        "recorded": now.isoformat(),
        "deadline": str(deadline),
    }
    if now >= deadline:
        return False
    dest = output / f"{day}.json"
    # Link finished bytes so a concurrent observer never reads a partial receipt.
    tmp = dest.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record, sort_keys=True))
    try:
        os.link(tmp, dest)
    except FileExistsError:
        return False
    finally:
        tmp.unlink()
    print(
        f"Frozen {day}: buy {directions.count('buy')}, sell {directions.count('sell')}, native {directions.count('native')}",
        flush=True,
    )
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("papers", type=Path)
    p.add_argument("centers", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--seconds", type=int, default=900)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    dates = [d.date() for d in pd.date_range("2025-08-15", "2025-08-26")]
    stop = time.monotonic() + a.seconds
    with connect(timeout=3, max_retries=0) as client:
        while time.monotonic() < stop:
            pending = [d for d in dates if not (a.output / f"{d}.json").exists()]
            if not pending:
                break
            for day in pending:
                try:
                    capture(client, a.papers, a.centers, a.output, day)
                except (APIError, OSError, ValueError, KeyError, StopIteration) as err:
                    print(day, type(err).__name__, str(err)[:100], flush=True)
            time.sleep(1.5)
