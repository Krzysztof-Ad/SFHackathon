"""Freeze and score V3 allocation challengers using the local ledger and writer log."""

import argparse
import hashlib
import json
import re
import time
from datetime import UTC, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation import LEDGER, paper_cash, policies, read_live
from v3_allocation_ladders import live_outlook, marked, plan

RECEIPT = re.compile(
    r"^(\S+) Accepted round ([\w-]+), rev \d+, 48 orders .* ([\d.]+)s left", re.MULTILINE
)


def capture(ledger, log, output):
    """Save the current unpublished 24-hour V3 book and candidate price/volume rows once."""
    receipts = list(RECEIPT.finditer(log.read_text()))
    if not receipts:
        return
    stamp, round_id, left = receipts[-1].groups()
    deadline = pd.Timestamp(stamp) + pd.Timedelta(seconds=float(left))
    if (deadline - pd.Timestamp.now(tz="UTC")).total_seconds() < 5:
        return
    frame, _ = read_live(ledger)
    selected = frame.round_id == round_id
    target = frame[selected]
    if len(target) != 24 or target.clearing.notna().any():
        return
    path = output / f"{target.index[0]:%Y-%m-%d}.json"
    if path.exists():
        return
    fast, slow = policies(frame, 14), policies(frame, 28)
    rows = {
        "incumbent": fast["V3_20"][selected].tolist(),
        "14d_conditional20": fast["conditional20"][selected].tolist(),
        "14d_mean20": fast["mean20"][selected].tolist(),
        "28d_sizing20": slow["sizing20"][selected].tolist(),
    }
    outlook = live_outlook(ledger)
    books = {
        str(cap): {
            name: [part[selected].tolist() for part in book]
            for name, book in plan(frame, cap, outlook).items()
        }
        for cap in (60, 180)
    }
    payload = {
        "rows": rows,
        "books": books,
        "round_id": round_id,
        "row_columns": ["bid_eur_mwh", "ask_eur_mwh", "buy_mw", "sell_mw"],
        "book_arrays": ["buy_limits_eur_mwh", "sell_limits_eur_mwh", "size_mw_per_side"],
        "gate": str(target.index[0] - pd.Timedelta(hours=12)),
        "logged_deadline": str(deadline),
        "accepted_at": target.accepted_at.iloc[0],
        "capture_time": datetime.now(UTC).isoformat(),
        "delivery": [stamp.isoformat() for stamp in target.index],
    }
    if (deadline - pd.Timestamp.now(tz="UTC")).total_seconds() < 2:
        return
    data = json.dumps(payload, sort_keys=True, indent=2)
    with path.open("x") as handle:
        handle.write(data)
    print(path, hashlib.sha256(data.encode()).hexdigest(), flush=True)


def released_captures(output, frame):
    """Yield each valid predeadline file and its 24 matched, settled hourly products."""
    for path in sorted(output.glob("*.json")):
        item = json.loads(path.read_text())
        target = frame[frame.round_id == item["round_id"]]
        if len(target) != 24 or not target.complete.all() or target.spread.isna().any():
            continue
        if [stamp.isoformat() for stamp in target.index] != item["delivery"]:
            raise ValueError(f"Captured products do not match the settled round in {path}")
        if pd.Timestamp(item["capture_time"]) >= pd.Timestamp(item["logged_deadline"]):
            raise ValueError(f"The capture was not before the logged deadline in {path}")
        yield path, item, target


def score(ledger, output):
    """Print same-tape comparisons for captured rounds with 24 settled products."""
    frame, _ = read_live(ledger)
    rows = []
    for path, item, target in released_captures(output, frame):
        clearing, spread = target[["clearing", "spread"]].to_numpy().T
        for name, orders in item.get("rows", {}).items():
            for stress in (0, 5, 15):
                pnl, mwh = paper_cash(np.asarray(orders).T, clearing, spread, stress)
                rows.append((path.stem, 20, name, stress, pnl.sum(), mwh.sum()))
        for cap, books in item.get("books", {}).items():
            for name, book in books.items():
                for stress in (0, 5, 15):
                    pnl, mwh = marked(*map(np.asarray, book), clearing, spread, stress)
                    rows.append((path.stem, int(cap), name, stress, pnl.sum(), mwh.sum()))
    scored = pd.DataFrame(rows, columns=["day", "cap", "policy", "stress", "pnl", "mwh"])
    print(scored.round(2).to_string(index=False))
    if not scored.empty:
        print(scored.groupby(["cap", "policy", "stress"])[["pnl", "mwh"]].sum().round(2).to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("watch", "score"))
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--log", type=Path, help="Local writer log beside the ledger by default")
    parser.add_argument(
        "--output", type=Path, required=True, help="Directory for prospective paper books"
    )
    parser.add_argument("--seconds", type=int, default=540, help="Maximum watch duration in seconds")
    args = parser.parse_args()
    if args.action == "score":
        score(args.ledger, args.output)
        return
    log = args.log or args.ledger.with_name("writer.log")
    args.output.mkdir(parents=True, exist_ok=True)
    until = time.monotonic() + args.seconds
    while time.monotonic() < until:
        capture(args.ledger, log, args.output)
        time.sleep(5)


if __name__ == "__main__":
    main()
