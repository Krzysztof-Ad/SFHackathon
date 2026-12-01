"""Capture two frozen-opening-fit books while the server still shows the same open round."""

import argparse
from contextlib import closing, redirect_stdout
from datetime import date, timedelta
from importlib.util import spec_from_file_location, module_from_spec
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

import numpy as np
import pandas as pd
from sf_hackathon_client import APIError

from sfhackathon import connect
from sfhackathon.strategy_outages import fit_outage_spread, selective_outage_orders

HOUR = pd.Timedelta(hours=1)
DAY = timedelta(days=1)
FIT_GATE = pd.Timestamp("2024-12-31T12:00:00Z")


def load(name, path):
    """Load a pinned local module without running its CLI."""
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def date_columns(frame):
    """Normalize organizer notice timestamps to UTC."""
    for col in ("published_utc", "start_utc", "end_utc"):
        frame[col] = pd.to_datetime(frame[col], utc=True)
    return frame

def outage_features(notices, rows):
    """Return expected extension MW for rows using notices available at their gates."""
    from replay_planned_outages import extension_features

    rows = rows.assign(delivery_day=rows.index.normalize(), gate_utc=rows.index.normalize() - 12 * HOUR)
    with redirect_stdout(io.StringIO()):
        return extension_features(notices, rows)["survival"]

class StaleRound(ValueError):
    """The server did not confirm the selected live snapshot."""


def check_feed(feed, game_id, round_id, gate):
    """Return a feed only when its game, round, and simulated gate match."""
    if (str(feed.get("game_id")) != game_id or str(feed.get("as_of_round_id")) != round_id
            or feed.get("as_of_simulated_at") != gate):
        raise StaleRound("Feed came from a different round or gate")
    return feed

def seconds(status):
    """Return seconds left in the open round using its status response's server time."""
    current = status.get("current_round") or {}
    if current.get("state") != "open":
        return 0
    return (current["submission_deadline"] - status["server_time"]).total_seconds()


def confirm_open(first, second):
    """Require both reads to identify the same open round before its unchanged deadline."""
    old, new = first["current_round"], second.get("current_round") or {}
    if (str(second["game"]["id"]) != str(first["game"]["id"])
            or second["game"]["history_revision"] != first["game"]["history_revision"]
            or str(new.get("id")) != str(old["id"])
            or new.get("submission_deadline") != old["submission_deadline"]
            or seconds(second) < 2
            or not first["server_time"] <= second["server_time"] < old["submission_deadline"]):
        raise StaleRound("Server no longer confirms the original open round")


def pacer(function, **kwargs):
    """Space market-data requests to leave room in the team budget."""
    time.sleep(0.45)
    return function(**kwargs)

def capture(args, v4, live, client, first, train, archived_notices, model, challenger, commodities, context):
    """Plan one-MW books and save exact orders only while the server confirms the auction is open."""
    started = time.monotonic()
    current = first["current_round"]
    game_id = str(first["game"]["id"])
    round_id = str(current["id"])
    delivery = current["delivery_day"]
    deadline = current["submission_deadline"]
    brief = pacer(client.get_round_brief, round_id=round_id)
    gate = brief["simulated_gate_at"]
    if str(brief.get("game_id", game_id)) != game_id or str(brief.get("round_id", round_id)) != round_id:
        raise StaleRound("Brief came from a different round")
    windows = ((delivery - 3 * DAY, delivery), (delivery, delivery + DAY))
    notice_rows = []
    for lower, upper in windows:
        feed = check_feed(pacer(client.get_outage_notices, delivery_from=lower, delivery_to=upper), game_id, round_id, gate)
        notice_rows.extend(feed["rows"])
    if any(pd.Timestamp(row["published_utc"]) > gate for row in notice_rows):
        raise StaleRound("Notice published after the selected simulated gate")
    notices = archived_notices
    if notice_rows:
        notices = pd.concat((notices, date_columns(pd.DataFrame(notice_rows))), ignore_index=True).drop_duplicates(["event_id", "version"])
    products = pd.DatetimeIndex(brief["products"])
    outlook = v4.indexed(pd.DataFrame(brief["outlook"])).reindex(products)
    extra = outage_features(notices, outlook)
    if args.nonzero_after and not extra.gt(0).any():
        second = client.get_game_status()
        confirm_open(first, second)
        print(f"Exposure-free {delivery} at {gate}, verified open {second['server_time']}, {len(notice_rows)} notice rows", flush=True)
        return False
    market = check_feed(pacer(client.get_round_data, delivery_from=delivery - 2 * DAY, delivery_to=delivery), game_id, round_id, gate)
    forecast = check_feed(pacer(client.get_forecasts, delivery_from=delivery, delivery_to=delivery + DAY), game_id, round_id, gate)
    context = live._gate_context(market, brief, game_id, round_id, context.loc[context.index < products.min()])
    revisions = v4.compute_revisions_from_rows(forecast["rows"])
    inputs = v4.attach_revisions(v4.attach_commodities(outlook, commodities), revisions)
    da, spread, utilization = v4.predict_components(model, inputs, history_context=context)
    _, extended = v4.build_feature_matrices(inputs, history_context=context)
    extended_spread = challenger.predict(extended, extra)
    caps = {**brief["order_constraints"]}
    for side in ("buy", "sell"):
        key = f"max_{side}_mw_per_product"
        caps[key] = min(1.0, caps[key])
    caps["max_orders_per_side_per_product"] = min(1, caps["max_orders_per_side_per_product"])
    book_brief = {**brief, "order_constraints": caps}
    books = {
        "v4": v4.build_bayesian_orders(book_brief, da, spread, utilization),
        "v4_plus_outages": v4.build_bayesian_orders(book_brief, da, extended_spread, utilization),
        "v4_outages_only_when_active": selective_outage_orders(
            v4, book_brief, da, spread, extended_spread, extra, utilization),
    }
    for book in books.values():
        if any(not 0 < order.volume_mw <= 1 for order in book):
            raise StaleRound("A paper order exceeded its 1 MW cap")
    second = client.get_game_status()
    confirm_open(first, second)
    data = {"game_id": game_id, "history_revision": first["game"]["history_revision"],
            "round_id": round_id, "delivery_day": delivery, "gate_utc": gate,
            "fit_gate_utc": FIT_GATE,
            "latest_training_hour_utc": train.index[-1], "fit_n_products": len(train),
            "v4_release": args.v4_release.name, "read_before_utc": first["server_time"],
            "read_after_utc": second["server_time"], "submission_deadline_utc": deadline,
            "planning_elapsed_seconds": time.monotonic() - started, "caps": caps,
            "notice_count": len({(row["event_id"], row["version"]) for row in notice_rows}),
            "book_predictions": {str(hour): {"clearing": float(c), "base_spread": float(s),
                                 "extended_spread": float(e), "expected_extension_mw": float(m)}
                                 for hour, c, s, e, m in zip(products, da, spread, extended_spread, extra)},
            "books": {name: [order.to_json() for order in book] for name, book in books.items()}}
    payload = (json.dumps(data, default=str, sort_keys=True, indent=2) + "\n").encode()
    target = args.output_dir / f"{round_id}.json"
    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(payload)
    print(f"Capture {target}\nSHA-256 {hashlib.sha256(payload).hexdigest()}", flush=True)
    print(f"Delivery {delivery}, gate {gate}, server {first['server_time']} to {second['server_time']}, deadline {deadline}", flush=True)
    print(f"Notices {data['notice_count']}; nonzero extension hours {(extra > 0).sum()}; peak {extra.max():.2f} MW; mean abs spread change {np.abs(extended_spread-spread).mean():.3f} EUR/MWh", flush=True)
    return True

def main():
    """Fit from the archive, then capture a verified prospective comparison without submitting orders."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="Extracted verified archive directory")
    parser.add_argument("--ledger", type=Path, required=True, help="Writer SQLite ledger, opened read-only")
    parser.add_argument("--v4-release", type=Path, required=True, help="Pinned V4 checkout with src/strategy.py and src/live.py")
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory for private exact-quote capture files")
    parser.add_argument("--nonzero-after", type=date.fromisoformat,
                        help="Require an active expected outage and scan the next three delivery dates")
    args = parser.parse_args()

    v4 = load("sfhackathon.strategy", args.v4_release / "src/strategy.py")
    live = load("paper_pinned_live", args.v4_release / "src/live.py")
    from replay_physical_spread import with_live

    archive_commodities = v4.load_commodities(args.archive)
    history = v4.indexed(pd.read_parquet(args.archive / "prices_hourly"))
    history = v4.attach_revisions(v4.attach_commodities(history, archive_commodities), v4.load_revisions(args.archive))
    archived_notices = date_columns(pd.read_parquet(args.archive / "thermal_notices"))
    train = history.loc[history.index + HOUR <= FIT_GATE].dropna(subset=[v4.CLEAR, v4.SETTLE])
    model = v4.fit_settlement(train)
    challenger = fit_outage_spread(v4, model, train, outage_features(archived_notices, train))
    ledger = args.ledger.resolve()
    context = with_live(history, archive_commodities, ledger, v4)
    with closing(sqlite3.connect(f"{ledger.as_uri()}?mode=ro", uri=True)) as db:
        quotes = pd.read_sql_query("""
            SELECT delivery_date, commodity, price FROM live_commodities
            WHERE julianday(trade_date) <= julianday(delivery_date, '-12 hours')
        """, db)
    quotes["delivery_date"] = pd.to_datetime(quotes["delivery_date"], utc=True)
    commodities = quotes.pivot(index="delivery_date", columns="commodity", values="price").combine_first(archive_commodities)
    args.output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    after = args.nonzero_after
    last_day = after + 3 * DAY if after else None
    stop_waiting = time.monotonic() + 240
    with connect(timeout=2.0, max_retries=0) as client:
        last_round = None
        while time.monotonic() < stop_waiting:
            first = client.get_game_status()
            remain = seconds(first)
            current = first.get("current_round") or {}
            round_id = str(current.get("id"))
            delivery = current.get("delivery_day")
            if delivery and last_day is None:
                last_day = delivery + 2 * DAY
            if delivery and last_day and delivery > last_day:
                print(f"No matching capture through {last_day}", flush=True)
                return
            if remain < 14 or round_id == last_round or (after and delivery and delivery <= after):
                time.sleep(max(1.0, min(60.0, remain + 0.4)))
                continue
            last_round = round_id
            try:
                if capture(args, v4, live, client, first, train, archived_notices, model, challenger, commodities, context):
                    return
                if delivery == last_day:
                    return
            except APIError as error:
                print(f"Skipped {round_id}: {error.code or error.status_code}", flush=True)
                time.sleep(max(2.0, error.retry_after or 0))
            except StaleRound as error:
                print(f"Skipped {round_id}: {error}", flush=True)
                time.sleep(2)
        raise SystemExit("No matching prospective capture")

if __name__ == "__main__":
    main()
