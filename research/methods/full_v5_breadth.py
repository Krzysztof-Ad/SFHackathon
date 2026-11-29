"""Choose between the original tapered V5 and native V3 from released competitor P&L."""

import argparse
from datetime import date, datetime, timedelta, UTC
import hashlib
import json
import os
from pathlib import Path
import time

import pandas as pd

TEAM = "2Good2BeTrue"
DAY = timedelta(days=1)


def signal(day, receipt, boards):
    """Return the latest observable two-noon breadth and the full book selected for day."""
    gate = pd.Timestamp(receipt["gate"])
    deadline = pd.Timestamp(receipt["deadline"])
    if gate != pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12):
        raise ValueError("Unexpected simulated gate")
    choice = {
        "day": str(day),
        "round_id": receipt["round_id"],
        "deadline": str(deadline),
        "rises": None,
        "falls": None,
        "book": "v3_native",
        "inputs": [],
    }
    scores = []
    for cutoff in [gate - DAY, gate]:
        path = boards / f"{cutoff.date()}.json"
        if not path.exists():
            return choice
        raw = path.read_bytes()
        board = json.loads(raw)
        if (
            board["game_id"] != receipt["game_id"]
            or board["frozen_at"]
            or pd.Timestamp(board["as_of_simulated_at"]) != cutoff
            or pd.Timestamp(board["server_time"]) >= deadline
        ):
            return choice
        entries = {
            e["team_name"]: e["released_pnl_eur"]
            for e in board["entries"]
            if e["team_name"] != TEAM
        }
        if len(entries) != 20:
            return choice
        scores.append((board["history_revision"], entries))
        choice["inputs"].append(hashlib.sha256(raw).hexdigest())
    (rev0, past), (rev1, present) = scores
    if rev0 != rev1 or set(past) != set(present):
        return choice
    choice["rises"] = sum(present[k] > past[k] for k in past)
    choice["falls"] = sum(present[k] < past[k] for k in past)
    if choice["rises"] >= 14:
        choice["book"] = "v5_no_trail"
    return choice


def history(gates, boards, outcomes, start, end, live_receipts=None):
    """Compare paired complete 24-hour books, checking saved decisions for forward dates."""
    if outcomes.suffix == ".csv":
        paired = pd.read_csv(outcomes, parse_dates=["hour"]).set_index("hour")
        cash = paired.rename(columns={"v3": "v3_native", "v5": "v5_no_trail"})[
            ["v3_native", "v5_no_trail"]
        ]
        movement = paired.changed
    else:
        raw = pd.read_parquet(outcomes)
        raw = raw[raw.cap.eq(60) & raw.model.isin(["v3_native", "v5_no_trail"])]
        cash = raw.pivot(index="time", columns="model", values="pnl")
        pos = raw.pivot(index="time", columns="model", values="position")
        movement = (pos.v5_no_trail - pos.v3_native).abs()
    records = []
    for day in pd.date_range(start, end).date:
        r = gates / f"{day}.json"
        if not r.exists():
            continue
        src = json.loads(r.read_bytes())
        if pd.Timestamp(src["server_after_book"]) >= pd.Timestamp(src["deadline"]):
            continue
        times = pd.date_range(str(day), freq="h", periods=24, tz="UTC")
        paired = cash.reindex(times)
        changes = movement.reindex(times)
        if paired.isna().any().any() or changes.isna().any():
            continue
        decision = signal(day, src, boards)
        if live_receipts is not None:
            registered = live_receipts / f"{day}.json"
            if not registered.exists():
                continue
            proof = json.loads(registered.read_bytes())
            if proof["round_id"] != src["round_id"] or pd.Timestamp(
                proof["captured"]
            ) >= pd.Timestamp(src["deadline"]):
                raise ValueError("Invalid gate receipt")
            decision = proof
        changed = changes.sum()
        totals = paired.sum()
        choose = decision["book"] == "v5_no_trail"
        records.append(
            dict(
                day=day,
                rises=decision["rises"],
                falls=decision["falls"],
                v5_selected=choose,
                v3=totals.v3_native,
                v5=totals.v5_no_trail,
                switched=totals[decision["book"]],
                changed_mwh=changed,
                edge5_vs_v3=(totals.v5_no_trail - totals.v3_native - 5 * changed)
                if choose
                else 0,
            )
        )
    return pd.DataFrame(records)


def watch(gates, boards, dest, first, last):
    """Write each gate's choice once while both alternatives can still be submitted."""
    dest.mkdir(parents=True, exist_ok=True)
    stop = time.monotonic() + 950
    days = pd.date_range(first, last).date
    while time.monotonic() < stop:
        for day in days:
            output = dest / f"{day}.json"
            r = gates / f"{day}.json"
            if output.exists() or not r.exists():
                continue
            src = json.loads(r.read_bytes())
            now = datetime.now(UTC)
            deadline = datetime.fromisoformat(src["deadline"])
            if now >= deadline:
                continue
            record = signal(day, src, boards)
            if record["rises"] is None and (deadline - now).total_seconds() > 3:
                continue
            record["captured"] = datetime.now(UTC).isoformat()
            tmp = dest / f"{day}.{os.getpid()}.tmp"
            tmp.write_text(json.dumps(record))
            try:
                if datetime.now(UTC) < deadline:
                    os.link(tmp, output)
                    print(day, record["rises"], record["book"], flush=True)
            finally:
                tmp.unlink()
        if (dest / f"{days[-1]}.json").exists():
            break
        time.sleep(0.5)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gates", type=Path)
    p.add_argument("boards", type=Path)
    p.add_argument("first")
    p.add_argument("last")
    p.add_argument("output", type=Path)
    p.add_argument("--outcomes", type=Path)
    p.add_argument("--receipts", type=Path)
    a = p.parse_args()
    if a.outcomes:
        frame = history(a.gates, a.boards, a.outcomes, a.first, a.last, a.receipts)
        frame.to_csv(a.output, index=False, float_format="%.4f")
        print(
            frame.groupby("v5_selected")[
                ["v3", "v5", "switched", "changed_mwh", "edge5_vs_v3"]
            ]
            .agg(["sum", "size"])
            .round()
            .to_string()
        )
    else:
        watch(a.gates, a.boards, a.output, a.first, a.last)
