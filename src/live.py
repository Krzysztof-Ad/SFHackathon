"""Run the 1 MW settlement pilot, with a durable record of every intended write."""

import fcntl
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pandas as pd
from sf_hackathon_client import APIError, Order, SubmissionRequest, download_history

from sfhackathon import connect
from sfhackathon.strategy import CACHE, CLEAR, SETTLE, fit_settlement, indexed, plan_orders, validate_orders

STATE = Path.home() / ".local" / "state" / "sfhackathon" / "live"
WRITE_MARGIN = 3.0
REGISTRATION_ID = "5b000001-7c41-43bb-a38e-89ad9581b881"


def log(message):
    """Print an immediately visible and UTC-timestamped trading event."""
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}", flush=True)


def record(db, round_id, state, *, payload=None, evidence=None):
    """Commit a round's decision and evidence, retaining its original submission on later updates."""
    db.execute("""
        INSERT INTO rounds(round_id, state, payload, evidence) VALUES (?, ?, ?, ?)
        ON CONFLICT(round_id) DO UPDATE SET state=excluded.state,
            payload=COALESCE(excluded.payload, rounds.payload), evidence=excluded.evidence
    """, (round_id, state, json.dumps(payload) if payload is not None else None,
          json.dumps(evidence, default=str) if evidence is not None else None))
    db.commit()


def restore(payload):
    """Reconstruct the exact original request from a committed ledger entry."""
    data = json.loads(payload)
    orders = tuple(Order(**{**row, "delivery_utc": datetime.fromisoformat(row["delivery_utc"])})
                   for row in data["orders"])
    return SubmissionRequest(data["expected_revision"], orders, UUID(data["submission_id"]))


def reconcile(db, client, round_id, request, *, closed):
    """Read the original book and decide if an identical retry is still needed."""
    book = client.get_orders(round_id)
    revision = book["revision"]
    submission_id = (book.get("submission") or {}).get("submission_id")
    if book.get("voided_by"):
        state = "voided"
    elif str(submission_id) == str(request.submission_id):
        state = "accepted"
    elif revision == request.expected_revision:
        if not closed:
            return True
        state = "expired"
    elif not closed and revision == request.expected_revision + 1 and not submission_id:
        # An idempotent replay retrieves our receipt or meets the revision guard.
        return True
    else:
        state = "changed_book"
    record(db, round_id, state, evidence=book)
    log(f"Round {round_id} reconciled as {state}, revision {revision}")
    return False


def eligible(status, game_id, round_id, started):
    """Require the same open round and enough server-clock time for a single request."""
    game = status.get("game")
    current = status.get("current_round")
    if (not game or str(game["id"]) != game_id or game["state"] not in {"running", "pause_requested"}
            or not current or str(current["id"]) != round_id or current["state"] != "open" or current.get("voided_by")):
        return False
    remaining = (current["submission_deadline"] - status["server_time"]).total_seconds()
    return remaining - (time.monotonic() - started) > WRITE_MARGIN


def collect_result(db, client, game, open_id):
    """Refresh one accepted round's released fills and P&L after the current bidding decision."""
    revision = game["history_revision"]
    now = time.time()
    row = db.execute("""
        SELECT r.round_id FROM rounds r LEFT JOIN results s USING(round_id)
        WHERE r.state='accepted' AND r.round_id != ? AND json_extract(r.evidence, '$.game_id')=?
          AND (s.round_id IS NULL OR s.history_revision != ? OR (s.complete=0 AND s.retry_at <= ?))
        ORDER BY COALESCE(s.retry_at, 0), r.rowid LIMIT 1
    """, (open_id, str(game["id"]), revision, now)).fetchone()
    if not row:
        return
    round_id = row[0]
    try:
        result = client.get_team_results(round_id)
    except APIError as error:
        if error.code != "results_not_ready" and error.status_code != 404:
            raise
        result = None
    score = (result or {}).get("score") or {}
    complete = bool(score.get("pnl_complete") or (result or {}).get("voided_by"))
    db.execute("""
        INSERT INTO results VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(round_id) DO UPDATE SET history_revision=excluded.history_revision,
            complete=excluded.complete, retry_at=excluded.retry_at, data=excluded.data
    """, (round_id, revision, complete, now + 30, json.dumps(result, default=str)))
    db.commit()
    if complete:
        log(f"Round {round_id} result: filled {score.get('traded_mwh')} MWh, P&L {score.get('pnl_eur')} EUR")


def play(client, db, game_id, round_id, history, models):
    """Prepare at most one complete book for this round and retry only its persisted request."""
    row = db.execute("SELECT state, payload FROM rounds WHERE round_id=?", (round_id,)).fetchone()
    if row:
        if row[0] != "pending":
            return
        request = restore(row[1])
        if not reconcile(db, client, round_id, request, closed=False):
            return
    else:
        brief = client.get_round_brief(round_id)
        if str(brief.get("round_id", round_id)) != round_id or str(brief.get("game_id", game_id)) != game_id:
            raise ValueError("Brief identifier mismatch")
        gate = pd.Timestamp(brief["simulated_gate_at"])
        count = history.index.searchsorted(gate - pd.Timedelta(hours=1), side="right")
        if count not in models:
            models.clear()
            models[count] = fit_settlement(history.iloc[:count])
        try:
            # Enforce the round's limits at the write boundary even if a future planner omits its guard.
            orders = validate_orders(brief, plan_orders(models[count], brief))
        except (KeyError, TypeError, ValueError) as error:
            record(db, round_id, "invalid_plan", evidence={"reason": str(error)})
            log(f"Skipped round {round_id}: invalid brief or order plan ({error})")
            return
        if not orders:
            record(db, round_id, "no_orders")
            log(f"Round {round_id} has no eligible orders")
            return
        book = client.get_orders(round_id)
        if str(book["round_id"]) != round_id or str(book["game_id"]) != game_id:
            raise ValueError("Book identifier mismatch")
        registration = (book.get("submission") or {}).get("submission_id") == REGISTRATION_ID
        if book.get("voided_by") or book["orders"] or (book["revision"] != 0 and not registration):
            record(db, round_id, "existing_book", evidence=book)
            log(f"Round {round_id} already has a team book at revision {book['revision']}")
            return
        request = SubmissionRequest(book["revision"], tuple(orders))
        record(db, round_id, "pending", payload=request.to_json())

    started = time.monotonic()
    if not eligible(client.get_game_status(), game_id, round_id, started):
        return
    try:
        receipt = client.submit_orders(round_id, request)
    except APIError as error:
        if error.code in {"revision_conflict", "submission_id_conflict", "round_voided",
                          "submission_limit_reached", "round_closed", "game_not_active"}:
            if error.code in {"round_closed", "game_not_active", "revision_conflict", "round_voided"}:
                reconcile(db, client, round_id, request, closed=True)
            else:
                record(db, round_id, error.code, evidence={"revision": request.expected_revision})
            log(f"Round {round_id} write returned {error.code}")
            return
        if error.status_code == 422:
            record(db, round_id, "rejected", evidence={"code": error.code})
        raise
    record(db, round_id, "accepted", evidence=receipt)
    log(f"Accepted round {round_id}, revision {receipt['revision']}, {len(request.orders)} orders")


def run(client, db):
    """Trade each open round until the game ends or the process receives a stop signal."""
    team = client.get_team()
    if team["name"] != "2Good2BeTrue" or team["read_only"]:
        raise SystemExit("The pilot requires the write-enabled 2Good2BeTrue key.")
    summary = download_history(client, CACHE)
    game_id = str(summary.game_id)
    if os.environ.get("SF_HACKATHON_GAME_ID", game_id) != game_id:
        log("The configured event is no longer active. Exiting.")
        return
    history = indexed(pd.read_parquet(summary.destination / "prices_hourly")).dropna(subset=[CLEAR, SETTLE])
    models = {}
    log(f"Loaded {len(history)} released archive hours for game {game_id}")
    while True:
        delay = 2.0
        try:
            started = time.monotonic()
            status = client.get_game_status()
            game, current = status["game"], status.get("current_round")
            round_id = str(current["id"]) if current else ""
            if eligible(status, game_id, round_id, started):
                play(client, db, game_id, round_id, history, models)
            open_id = round_id if current and current["state"] == "open" and game and str(game["id"]) == game_id else ""
            previous = db.execute("SELECT round_id, payload FROM rounds WHERE state='pending' AND round_id != ?",
                                  (open_id,)).fetchall()
            for old_id, payload in previous:
                try:
                    reconcile(db, client, old_id, restore(payload), closed=True)
                except APIError as error:
                    if error.status_code != 404 and error.code != "round_voided":
                        raise
                    record(db, old_id, "unavailable", evidence={"code": error.code})
            if game and str(game["id"]) != game_id:
                log("The active game changed. Exiting.")
                return
            if game:
                collect_result(db, client, game, open_id)
            scheduled_end = game.get("scheduled_end_at") if game else None
            if game and (game["state"] == "finished" or
                         (game["state"] == "stopped" and scheduled_end and status["server_time"] >= scheduled_end)):
                if round_id:
                    pending = db.execute("SELECT payload FROM rounds WHERE state='pending' AND round_id=?",
                                         (round_id,)).fetchone()
                    if pending:
                        reconcile(db, client, round_id, restore(pending[0]), closed=True)
                log(f"Game {game['state']}")
                return
            if current and current["state"] == "open":
                seconds = (current["submission_deadline"] - status["server_time"]).total_seconds()
                done = db.execute("SELECT state FROM rounds WHERE round_id=?", (round_id,)).fetchone()
                if done and done[0] != "pending":
                    delay = max(1.0, min(15.0, seconds))
        except APIError as error:
            if error.status_code in (401, 403):
                raise SystemExit(f"Game API denied access ({error.status_code}).") from None
            log(f"Game API {error.status_code or 'transport error'} {error.code or ''}")
            delay = max(delay, error.retry_after or 0)
        time.sleep(delay)


def main():
    """Acquire the local writer lock, open the ledger and start the live pilot."""
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A local pilot writer already holds the lock.") from None
        with sqlite3.connect(STATE / "ledger.sqlite3") as db, connect(timeout=2.0, max_retries=0) as client:
            db.execute("""CREATE TABLE IF NOT EXISTS rounds (
                round_id TEXT PRIMARY KEY, state TEXT NOT NULL, payload TEXT, evidence TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS results (
                round_id TEXT PRIMARY KEY, history_revision INTEGER, complete INTEGER, retry_at REAL, data TEXT)""")
            run(client, db)


if __name__ == "__main__":
    main()
