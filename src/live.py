"""Run the live trader with durable order logging, live market ingestion and background refitting."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
from uuid import UUID

import pandas as pd
from sf_hackathon_client import APIError, Order, SubmissionRequest, download_history

from sfhackathon import connect
from sfhackathon.strategy import (
    CACHE,
    CLEAR,
    COMMODITIES,
    SETTLE,
    attach_commodities,
    fit_settlement,
    indexed,
    load_commodities,
    plan_orders,
    validate_orders,
)

STATE = Path.home() / ".local" / "state" / "sfhackathon" / "live"
ENTRY_MARGIN = 1.5  # Seconds required to begin preparing a round.
SUBMIT_MARGIN = 0.7  # Seconds required to send a prepared PUT.
POLL_IDLE = 0.5  # Fast polling between rounds for 60s -> 30s -> 20s cadence.
REGISTRATION_ID = "5b000001-7c41-43bb-a38e-89ad9581b881"


def log(message: str) -> None:
    """Print an immediately visible UTC-timestamped trading event."""
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}", flush=True)


def _open_db(path: Path) -> sqlite3.Connection:
    """Open SQLite in WAL mode so readers (results.py, monitoring) never contend with the writer."""
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("""CREATE TABLE IF NOT EXISTS rounds (
        round_id TEXT PRIMARY KEY, state TEXT NOT NULL, payload TEXT, evidence TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS results (
        round_id TEXT PRIMARY KEY, history_revision INTEGER, complete INTEGER, retry_at REAL, data TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS live_market (
        delivery_utc TEXT PRIMARY KEY, delivery_day TEXT NOT NULL,
        day_ahead REAL, settlement REAL, realised_available INTEGER NOT NULL,
        voided_by TEXT, outlook_json TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS live_commodities (
        commodity TEXT NOT NULL, delivery_date TEXT NOT NULL,
        trade_date TEXT, price REAL NOT NULL,
        PRIMARY KEY (commodity, delivery_date))""")
    db.execute("""CREATE TABLE IF NOT EXISTS sync_meta (
        key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
    db.commit()
    return db


def record(db: sqlite3.Connection, round_id: str, state: str, *, payload=None, evidence=None) -> None:
    """Commit a round's decision and evidence, retaining its original submission on later updates."""
    db.execute("""
        INSERT INTO rounds(round_id, state, payload, evidence) VALUES (?, ?, ?, ?)
        ON CONFLICT(round_id) DO UPDATE SET state=excluded.state,
            payload=COALESCE(excluded.payload, rounds.payload), evidence=excluded.evidence
    """, (round_id, state, json.dumps(payload) if payload is not None else None,
          json.dumps(evidence, default=str) if evidence is not None else None))
    db.commit()


def restore(payload: str) -> SubmissionRequest:
    """Reconstruct the exact original request from a committed ledger entry."""
    data = json.loads(payload)
    orders = tuple(Order(**{**row, "delivery_utc": datetime.fromisoformat(row["delivery_utc"])})
                   for row in data["orders"])
    return SubmissionRequest(data["expected_revision"], orders, UUID(data["submission_id"]))


def _call_with_deadline(fn, deadline_mono: float, *, retry_not_ready: bool = True):
    """Execute one API call with short bounded retries while remaining round time permits."""
    backoff = 0.25
    while True:
        try:
            return fn()
        except APIError as error:
            if error.status_code == 503 and error.code == "maintenance":
                raise
            retryable = (
                error.status_code is None
                or error.status_code in {429, 502, 503, 504} and error.code != "submission_limit_reached"
                or (retry_not_ready and error.status_code == 409 and error.code in {"round_not_ready", "feed_not_ready"})
            )
            rem = deadline_mono - time.monotonic()
            if not retryable or rem <= SUBMIT_MARGIN + 0.35:
                raise
            wait = min(error.retry_after if error.retry_after is not None else backoff, max(0.05, rem - SUBMIT_MARGIN - 0.3))
            time.sleep(max(0.05, wait))
            backoff = min(backoff * 1.6, 1.0)


def reconcile(db: sqlite3.Connection, client, round_id: str, request: SubmissionRequest, *, closed: bool) -> bool:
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
        return True
    else:
        state = "changed_book"
    record(db, round_id, state, evidence=book)
    log(f"Round {round_id} reconciled as {state}, revision {revision}")
    return False


def round_deadline_mono(status: dict, started: float) -> float | None:
    """Anchor the current round's submission deadline onto the local monotonic clock."""
    current = status.get("current_round")
    if not current or current.get("submission_deadline") is None:
        return None
    return started + (current["submission_deadline"] - status["server_time"]).total_seconds()


def eligible(status: dict, game_id: str, round_id: str, deadline_mono: float | None, margin: float = ENTRY_MARGIN) -> bool:
    """Require the same open round and enough server-clock time remaining."""
    game = status.get("game")
    current = status.get("current_round")
    if (not game or str(game["id"]) != game_id or game["state"] not in {"running", "pause_requested"}
            or not current or str(current["id"]) != round_id or current["state"] != "open"
            or current.get("voided_by") or deadline_mono is None):
        return False
    return (deadline_mono - time.monotonic()) > margin


class LiveMarketStore:
    """Maintain live released hourly outcomes, commodity curves and asynchronous model refitting."""

    def __init__(self, db: sqlite3.Connection, history: pd.DataFrame, base_commodities: pd.DataFrame):
        self._db = db
        self._history = history.copy()
        self._history["is_live"] = False
        self._base_commodities = base_commodities.copy()
        self._lock = threading.Lock()
        self._commodities = self._load_commodities_from_db()
        self._live_frame = self._load_live_from_db()
        self._active_model = self._fit_combined()
        self._fitted_live_count = len(self._live_frame)
        self._refit_running = False
        self._last_comm_day: date | None = None
        self._backfilled = False
        self._last_history_revision: int | None = None

    def snapshot(self):
        """Return an immutable (model, commodities) pair for zero-latency hot-path inference."""
        with self._lock:
            return self._active_model, self._commodities

    def _load_commodities_from_db(self) -> pd.DataFrame:
        merged = self._base_commodities.copy()
        rows = self._db.execute("SELECT commodity, delivery_date, price FROM live_commodities").fetchall()
        if not rows:
            return merged
        updates: dict[str, dict[pd.Timestamp, float]] = {c: {} for c in COMMODITIES}
        for comm, d_str, price in rows:
            if comm in updates:
                updates[comm][pd.Timestamp(d_str, tz="UTC").normalize()] = float(price)
        for comm, mapping in updates.items():
            if mapping:
                ser = pd.Series(mapping)
                merged = merged.reindex(merged.index.union(ser.index).sort_values())
                merged.loc[ser.index, comm] = ser
        return merged.sort_index()

    def _load_live_from_db(self) -> pd.DataFrame:
        rows = self._db.execute("""
            SELECT delivery_utc, day_ahead, settlement, outlook_json
            FROM live_market
            WHERE realised_available = 1 AND voided_by IS NULL
              AND day_ahead IS NOT NULL AND settlement IS NOT NULL
            ORDER BY delivery_utc
        """).fetchall()
        if not rows:
            return pd.DataFrame()
        records = []
        for ts, da, settle, outlook_json in rows:
            rec = json.loads(outlook_json)
            rec["delivery_utc"] = ts
            rec[CLEAR] = float(da)
            rec[SETTLE] = float(settle)
            rec["is_live"] = True
            records.append(rec)
        df = pd.DataFrame(records)
        df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
        return df.drop_duplicates(subset=["delivery_utc"], keep="last").set_index("delivery_utc").sort_index()

    def _fit_combined(self, live_frame: pd.DataFrame | None = None, commodities: pd.DataFrame | None = None):
        lf = self._live_frame if live_frame is None else live_frame
        cm = self._commodities if commodities is None else commodities
        if lf is not None and not lf.empty:
            combined = pd.concat([self._history, lf], axis=0, sort=False)
            combined = combined[~combined.index.duplicated(keep="last")].sort_index()
        else:
            combined = self._history
        combined = attach_commodities(combined, cm).dropna(subset=[CLEAR, SETTLE])
        return fit_settlement(combined)

    def _upsert_round_data(self, payload: dict) -> int:
        days_voided = {str(d["delivery_day"]): d.get("voided_by") for d in payload.get("days", [])}
        outlook_by_ts = {}
        for row in payload.get("outlook", []):
            ts = row.get("delivery_start") or row.get("delivery_utc")
            if ts is not None:
                key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
                outlook_by_ts[key] = {k: v for k, v in row.items() if k not in {"delivery_start", "delivery_end"}}
        inserted = 0
        for row in payload.get("market", []):
            ts = row.get("delivery_start")
            if ts is None:
                continue
            key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
            day_str = key[:10]
            outlook = outlook_by_ts.get(key)
            if not outlook:
                continue
            da = row.get("day_ahead_price_eur_mwh")
            settle = row.get("settlement_price_eur_mwh")
            rel = 1 if row.get("realised_available") else 0
            voided = days_voided.get(day_str)
            self._db.execute("""
                INSERT INTO live_market(delivery_utc, delivery_day, day_ahead, settlement,
                                        realised_available, voided_by, outlook_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(delivery_utc) DO UPDATE SET
                    day_ahead=excluded.day_ahead, settlement=excluded.settlement,
                    realised_available=excluded.realised_available,
                    voided_by=excluded.voided_by, outlook_json=excluded.outlook_json
            """, (key, day_str, da, settle, rel, str(voided) if voided else None,
                  json.dumps(outlook, default=str)))
            inserted += 1
        if inserted:
            self._db.commit()
        return inserted

    def _schedule_refit(self) -> None:
        with self._lock:
            if self._refit_running:
                return
            live_copy = self._live_frame.copy()
            comm_copy = self._commodities.copy()
            target_count = len(live_copy)
            if target_count <= self._fitted_live_count:
                return
            self._refit_running = True

        def worker():
            try:
                t0 = time.monotonic()
                model = self._fit_combined(live_copy, comm_copy)
                with self._lock:
                    self._active_model = model
                    self._fitted_live_count = target_count
                log(f"Refitted model with {len(self._history)} archive + {target_count} live hours in {time.monotonic() - t0:.2f}s")
            except Exception as error:
                log(f"Background refit failed: {error}")
            finally:
                with self._lock:
                    self._refit_running = False

        threading.Thread(target=worker, daemon=True, name="model-refit").start()

    def sync_cold_path(self, client, game: dict, delivery_day: date | None, deadline_mono: float | None) -> None:
        """Refresh live outcomes and commodity curves during the post-submission idle window."""
        def has_budget() -> bool:
            return deadline_mono is None or (deadline_mono - time.monotonic()) > 3.5

        revision = game.get("history_revision")
        if self._last_history_revision is not None and revision != self._last_history_revision:
            try:
                rec = client.get_recoveries()
                log(f"History revision changed {self._last_history_revision} -> {revision}; recoveries={len(rec.get('recoveries', []))}")
                self._backfilled = False
            except APIError as error:
                log(f"Recovery check failed: {error.code or error.status_code}")
        self._last_history_revision = revision

        # 1. Fetch latest 3 released days (market + outlook + own results).
        if has_budget():
            try:
                data = client.get_round_data()
                self._upsert_round_data(data)
            except APIError as error:
                if error.code not in {"feed_not_ready", "round_not_ready"}:
                    log(f"Live round-data sync error: {error.code or error.status_code}")

        # 2. One-time backfill of any earlier live days between archive end and today (3-day chunks).
        if not self._backfilled and delivery_day is not None and has_budget():
            start_day = (self._history.index.max().normalize()).date()
            d = start_day
            finished = True
            while d < delivery_day:
                if not has_budget():
                    finished = False
                    break
                d_to = min(d + timedelta(days=3), delivery_day)
                # Skip chunks where all days already have 24 completed live rows.
                count = self._db.execute("""
                    SELECT COUNT(*) FROM live_market
                    WHERE delivery_day >= ? AND delivery_day < ? AND realised_available = 1
                """, (d.isoformat(), d_to.isoformat())).fetchone()[0]
                if count < 24 * (d_to - d).days:
                    try:
                        chunk = client.get_round_data(delivery_from=d, delivery_to=d_to)
                        self._upsert_round_data(chunk)
                    except APIError as error:
                        log(f"Backfill {d}..{d_to} error: {error.code or error.status_code}")
                        finished = False
                        break
                d = d_to
            self._backfilled = finished

        # 3. Refresh gas, coal, CO2 curves once per new simulated delivery day (or if missing).
        if delivery_day is not None and self._last_comm_day != delivery_day and has_budget():
            updated_all = True
            for comm in COMMODITIES:
                if not has_budget():
                    updated_all = False
                    break
                try:
                    curve = client.get_commodity_curve(
                        comm,
                        delivery_from=delivery_day,
                        delivery_to=delivery_day + timedelta(days=30),
                    )
                    trade_date = str(curve.get("trade_date") or "")
                    for row in curve.get("rows") or []:
                        d_val = row["delivery_date"]
                        d_str = d_val.isoformat()[:10] if hasattr(d_val, "isoformat") else str(d_val)[:10]
                        self._db.execute("""
                            INSERT INTO live_commodities(commodity, delivery_date, trade_date, price)
                            VALUES (?, ?, ?, ?)
                            ON CONFLICT(commodity, delivery_date) DO UPDATE SET
                                trade_date=excluded.trade_date, price=excluded.price
                        """, (comm, d_str, trade_date, float(row["price"])))
                    self._db.commit()
                except APIError as error:
                    log(f"Commodity {comm} sync error: {error.code or error.status_code}")
                    updated_all = False
            if updated_all:
                self._last_comm_day = delivery_day

        # Reload in-memory frames and kick off async refit if new completed live hours arrived.
        new_comm = self._load_commodities_from_db()
        new_live = self._load_live_from_db()
        with self._lock:
            self._commodities = new_comm
            self._live_frame = new_live
        # Refit every 12+ newly released live hours (once per simulated half-day).
        if len(new_live) >= self._fitted_live_count + 12:
            self._schedule_refit()


def collect_result(db: sqlite3.Connection, client, game: dict, open_id: str) -> None:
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
            log(f"Result poll for {round_id} failed: {error.code or error.status_code}")
            return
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
        pnl = score.get("released_pnl_eur")
        pnl_str = f"{pnl:,.2f}" if pnl is not None else "n/a"
        log(f"Round {round_id} result: filled {score.get('traded_mwh')} MWh, P&L {pnl_str} EUR")


def play(client, db: sqlite3.Connection, game_id: str, round_id: str,
         store: LiveMarketStore, deadline_mono: float, executor: ThreadPoolExecutor) -> None:
    """Prepare at most one complete book for this round and retry only its persisted request."""
    row = db.execute("SELECT state, payload FROM rounds WHERE round_id=?", (round_id,)).fetchone()
    if row:
        if row[0] != "pending":
            return
        request = restore(row[1])
        if not reconcile(db, client, round_id, request, closed=False):
            return
    else:
        # Fetch brief and current orders concurrently to cut hot-path latency in half.
        fut_brief = executor.submit(_call_with_deadline, lambda: client.get_round_brief(round_id), deadline_mono, retry_not_ready=True)
        fut_book = executor.submit(_call_with_deadline, lambda: client.get_orders(round_id), deadline_mono, retry_not_ready=False)
        brief = fut_brief.result()
        book = fut_book.result()

        if str(brief.get("round_id", round_id)) != round_id or str(brief.get("game_id", game_id)) != game_id:
            raise ValueError("Brief identifier mismatch")
        if str(book["round_id"]) != round_id or str(book["game_id"]) != game_id:
            raise ValueError("Book identifier mismatch")

        registration = (book.get("submission") or {}).get("submission_id") == REGISTRATION_ID
        if book.get("voided_by") or book["orders"] or (book["revision"] != 0 and not registration):
            record(db, round_id, "existing_book", evidence=book)
            log(f"Round {round_id} already has a team book at revision {book['revision']}")
            return

        model, commodities = store.snapshot()
        try:
            orders = validate_orders(brief, plan_orders(model, brief, commodities))
        except (KeyError, TypeError, ValueError) as error:
            record(db, round_id, "invalid_plan", evidence={"reason": str(error)})
            log(f"Skipped round {round_id}: invalid brief or order plan ({error})")
            return
        if not orders:
            record(db, round_id, "no_orders")
            log(f"Round {round_id} has no eligible orders")
            return
        request = SubmissionRequest(book["revision"], tuple(orders))
        record(db, round_id, "pending", payload=request.to_json())

    if (deadline_mono - time.monotonic()) <= SUBMIT_MARGIN:
        log(f"Round {round_id} missed submit margin ({deadline_mono - time.monotonic():.2f}s left)")
        return
    try:
        receipt = _call_with_deadline(
            lambda: client.submit_orders(round_id, request),
            deadline_mono,
            retry_not_ready=False,
        )
    except APIError as error:
        if error.code in {"revision_conflict", "submission_id_conflict", "round_voided",
                          "submission_limit_reached", "round_closed", "game_not_active"}:
            if error.code in {"round_closed", "game_not_active", "revision_conflict",
                              "submission_id_conflict", "round_voided"}:
                reconcile(db, client, round_id, request, closed=(error.code != "revision_conflict"))
            else:
                record(db, round_id, error.code, evidence={"revision": request.expected_revision})
            log(f"Round {round_id} write returned {error.code}")
            return
        if error.status_code == 422:
            record(db, round_id, "rejected", evidence={"code": error.code, "detail": str(error), "details": error.details})
            log(f"Round {round_id} rejected (422): {error}")
            return
        raise
    record(db, round_id, "accepted", evidence=receipt)
    total_buy = sum(o.volume_mw for o in request.orders if o.side == "buy")
    total_sell = sum(o.volume_mw for o in request.orders if o.side == "sell")
    log(f"Accepted round {round_id}, rev {receipt['revision']}, {len(request.orders)} orders "
        f"(buy {total_buy:.1f} MW / sell {total_sell:.1f} MW, {deadline_mono - time.monotonic():.1f}s left)")


def run(client, db: sqlite3.Connection) -> None:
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
    commodities = load_commodities(summary.destination)
    store = LiveMarketStore(db, history, commodities)
    log(f"Loaded {len(history)} archive hours + {store._fitted_live_count} live hours for game {game_id}")

    with ThreadPoolExecutor(max_workers=2) as executor:
        while True:
            delay = POLL_IDLE
            try:
                started = time.monotonic()
                status = client.get_game_status()
                game, current = status["game"], status.get("current_round")
                round_id = str(current["id"]) if current else ""
                deadline_mono = round_deadline_mono(status, started)

                if eligible(status, game_id, round_id, deadline_mono, ENTRY_MARGIN):
                    play(client, db, game_id, round_id, store, deadline_mono, executor)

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
                    delivery_day = current.get("delivery_day") if current else None
                    store.sync_cold_path(client, game, delivery_day, deadline_mono)
                    if deadline_mono is None or (deadline_mono - time.monotonic()) > 2.5:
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

                if current and current["state"] == "open" and deadline_mono is not None:
                    done = db.execute("SELECT state FROM rounds WHERE round_id=?", (round_id,)).fetchone()
                    if done and done[0] != "pending":
                        rem_now = deadline_mono - time.monotonic()
                        delay = max(0.3, min(8.0, rem_now - 0.5))
            except APIError as error:
                if error.status_code in (401, 403):
                    raise SystemExit(f"Game API denied access ({error.status_code}).") from None
                if error.status_code == 503 and error.code == "maintenance" and error.retry_after:
                    log(f"Game API maintenance; waiting {error.retry_after:.1f}s")
                    delay = error.retry_after
                else:
                    log(f"Game API {error.status_code or 'transport error'} {error.code or ''}")
                    delay = max(delay, min(error.retry_after or 0.5, 5.0))
            time.sleep(delay)


def main() -> None:
    """Acquire the local writer lock, open the WAL ledger and start the live trader."""
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A local pilot writer already holds the lock.") from None
        with _open_db(STATE / "ledger.sqlite3") as db, connect(timeout=2.5, max_retries=0) as client:
            run(client, db)


if __name__ == "__main__":
    main()
