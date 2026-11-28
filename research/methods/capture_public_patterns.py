"""Freeze public-pattern SDK orders while the matching October–November auctions are open."""

import json
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path

from sfhackathon import connect
from sfhackathon.public_pattern import EXPOSURES, plan_pattern_orders


def capture(directory):
    """Record one immutable paper book per open delivery day until the registered window ends."""
    directory.mkdir(exist_ok=True, parents=True)
    first, last = date(2025, 10, 30), date(2025, 11, 10)
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                status = client.get_game_status()
                current = status.get("current_round") or {}
                day = current.get("delivery_day")
                if day and day > last:
                    return
                target = directory / f"{day}.json"
                if (
                    day
                    and day >= first
                    and current.get("state") == "open"
                    and not target.exists()
                ):
                    rid = current["id"]
                    brief = client.get_round_brief(rid)
                    if brief.get("round_id", rid) != rid:
                        raise ValueError("Round mismatch")
                    books = {
                        s: [o.to_json() for o in plan_pattern_orders(brief, s)]
                        for s in EXPOSURES
                    }
                    proof = client.get_game_status()
                    deadline = current["submission_deadline"]
                    stamp = datetime.now(timezone.utc)
                    if (
                        proof["current_round"]["id"] == rid
                        and proof["current_round"]["state"] == "open"
                        and max(proof["server_time"], stamp) < deadline
                    ):
                        data = dict(
                            round_id=str(rid),
                            game_id=str(status["game"]["id"]),
                            delivery_day=str(day),
                            server=proof["server_time"].isoformat(),
                            recorded=stamp.isoformat(),
                            deadline=deadline.isoformat(),
                            books=books,
                        )
                        temp = target.with_suffix(f".{os.getpid()}.tmp")
                        temp.write_text(json.dumps(data))
                        try:
                            os.link(temp, target)
                        finally:
                            temp.unlink()
                        print("Captured", day, flush=True)
            except Exception as exc:
                print("Capture retry", type(exc).__name__, flush=True)
            time.sleep(2)


if __name__ == "__main__":
    capture(Path.home() / ".local/state/sfhackathon/research/top-three-paper")
