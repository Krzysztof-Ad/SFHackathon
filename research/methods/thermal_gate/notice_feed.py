"""Cache published thermal notice revisions in three-day windows; preserve version histories and response cutoffs."""

import json
import time
from pathlib import Path
import pandas as pd
from candidate import ARCHIVE, DAY
from frozen import DATA
from connection import connect

ROOT = DATA / "notice-routing"
COLUMNS = [
    "event_id",
    "unit_id",
    "version",
    "published_utc",
    "start_utc",
    "end_utc",
    "unavailable_mw",
]


def normalized(rows):
    """Return typed notice revisions with UTC publication and outage interval timestamps."""
    f = pd.DataFrame(rows, columns=COLUMNS)
    for name in ["published_utc", "start_utc", "end_utc"]:
        f[name] = pd.to_datetime(f[name], utc=True)
    return f


def fetch(client, lo, hi, dest):
    """Persist the complete published revision response plus issuing round and simulated cutoff."""
    feed = client.get_outage_notices(delivery_from=lo.date(), delivery_to=hi.date())
    x = normalized(feed["rows"])
    cutoff = pd.Timestamp(feed["as_of_simulated_at"])
    if (x.published_utc > cutoff).any():
        raise ValueError("Notice exceeds feed cutoff")
    dest.mkdir(exist_ok=True, parents=True, mode=0o700)
    path = dest / f"{lo.date()}-{hi.date()}.parquet"
    x.to_parquet(path, index=False)
    m = {
        k: str(feed.get(k))
        for k in ["game_id", "as_of_round_id", "as_of_simulated_at"]
    }
    m.update(lo=str(lo.date()), hi=str(hi.date()), rows=len(x))
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(m))
    tmp.replace(path.with_suffix(".json"))
    return x, feed


def cached():
    """Merge archived and completed live version slices, rejecting inconsistent event-version duplicates."""
    pieces = [normalized(pd.read_parquet(ARCHIVE / "thermal_notices"))]
    for d in ["backfill", "gate"]:
        for proof in (ROOT / d).glob("*.json"):
            pieces.append(pd.read_parquet(proof.with_suffix(".parquet")))
    f = pd.concat(pieces, ignore_index=True).drop_duplicates()
    if f.duplicated(["event_id", "version"]).any():
        raise ValueError("Conflicting event version")
    return f.sort_values(["published_utc", "version"])


def backfill():
    """Cache 2025 notice windows, prioritizing the recent post-June claim evaluation period."""
    lo = pd.Timestamp("2025-01-01", tz="UTC")
    end = pd.Timestamp("2025-08-11", tz="UTC")
    windows = list(pd.date_range(lo, end - DAY, freq="3D"))
    windows.sort(key=lambda t: (t < pd.Timestamp("2025-06-01", tz="UTC"), t))
    dest = ROOT / "backfill"
    with connect(timeout=6, max_retries=0) as client:
        for d in windows:
            until = min(end, d + 3 * DAY)
            proof = dest / f"{d.date()}-{until.date()}.json"
            if proof.exists():
                continue
            for attempt in range(4):
                try:
                    x, _ = fetch(client, d, until, dest)
                    print(d.date(), len(x), flush=True)
                    break
                except Exception as e:
                    print(d.date(), type(e).__name__, flush=True)
                    time.sleep(5 + attempt * 3)
            time.sleep(3.2)


if __name__ == "__main__":
    backfill()
