"""Run the V3 live trader with durable order logging, live market/fundamental ingestion and async refitting."""

from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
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
    attach_revisions,
    compute_revisions_from_rows,
    fit_settlement,
    indexed,
    load_commodities,
    load_revisions,
    plan_orders,
    validate_orders,
)

STATE = Path.home() / ".local" / "state" / "sfhackathon" / "live"
TRIAL_WIRE_VERSION = 1
ENTRY_MARGIN = 1.5  # Seconds required to begin preparing a round.
SUBMIT_MARGIN = 0.7  # Seconds required to send a prepared PUT.
POLL_IDLE = 0.5  # Fast polling between rounds for 60s -> 30s -> 20s cadence.
REGISTRATION_ID = "5b000001-7c41-43bb-a38e-89ad9581b881"


def log(message: str) -> None:
    """Print an immediately visible UTC-timestamped trading event."""
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}", flush=True)


def _open_db(path: Path) -> sqlite3.Connection:
    """Open SQLite in WAL mode and migrate live_market schema smoothly if upgrading."""
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("""CREATE TABLE IF NOT EXISTS rounds (
        round_id TEXT PRIMARY KEY, state TEXT NOT NULL, payload TEXT, evidence TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS results (
        round_id TEXT PRIMARY KEY, history_revision INTEGER, complete INTEGER, retry_at REAL, data TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS trial_rounds (
        trial_id TEXT NOT NULL, round_id TEXT NOT NULL, PRIMARY KEY (trial_id, round_id))""")

    db.execute("""CREATE TABLE IF NOT EXISTS live_market (
        delivery_utc TEXT PRIMARY KEY, delivery_day TEXT NOT NULL,
        day_ahead REAL, settlement REAL, realised_available INTEGER NOT NULL,
        voided_by TEXT, outlook_json TEXT NOT NULL,
        demand_mw REAL, wind_mw REAL, solar_mw REAL, thermal_available_mw REAL)""")
    existing_cols = {row[1] for row in db.execute("PRAGMA table_info(live_market)").fetchall()}
    for col in ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"):
        if col not in existing_cols:
            db.execute(f"ALTER TABLE live_market ADD COLUMN {col} REAL")
    db.execute("""CREATE TABLE IF NOT EXISTS live_commodities (
        commodity TEXT NOT NULL, delivery_date TEXT NOT NULL,
        trade_date TEXT, price REAL NOT NULL,
        PRIMARY KEY (commodity, delivery_date))""")
    db.execute("""CREATE TABLE IF NOT EXISTS live_revisions (
        delivery_utc TEXT PRIMARY KEY,
        rev_json TEXT NOT NULL)""")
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
                or (error.status_code in {429, 502, 503, 504} and error.code != "submission_limit_reached")
                or (retry_not_ready and error.status_code == 409 and error.code in {"round_not_ready", "feed_not_ready"})
            )
            rem = deadline_mono - time.monotonic()
            if not retryable or rem <= SUBMIT_MARGIN + 0.35:
                raise
            wait = min(error.retry_after if error.retry_after is not None else backoff,
                       max(0.05, rem - SUBMIT_MARGIN - 0.3))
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


def _round_market_rows(payload: dict, gate: datetime | None = None):
    """Join hourly market, outlook and actuals, with optional simulated gate clipping."""
    def by_start(rows):
        result = {}
        for row in rows:
            stamp = row.get("delivery_start") or row.get("delivery_utc")
            if isinstance(stamp, datetime):
                stamp = stamp.astimezone(timezone.utc).isoformat()
            if stamp is not None:
                result[stamp] = row
        return result

    outlooks = by_start(payload.get("outlook", []))
    fundamentals = by_start(payload.get("realised_fundamentals", []))
    for key, market in by_start(payload.get("market", [])).items():
        outlook = outlooks.get(key)
        if not outlook:
            continue
        if gate is not None:
            start = datetime.fromisoformat(key)
            if not gate - timedelta(hours=36) <= start < gate + timedelta(hours=12):
                continue
        released = bool(market.get("realised_available"))
        if gate is not None and market["delivery_end"] > gate:
            released = False
        fund = fundamentals.get(key, {})
        if not released or not fund.get("realised_available"):
            fund = {}
        yield (key, market.get("day_ahead_price_eur_mwh"), market.get("settlement_price_eur_mwh"),
               released, {k: v for k, v in outlook.items() if k not in {"delivery_start", "delivery_end"}},
               fund.get("demand_mw"), fund.get("wind_mw"), fund.get("solar_mw"), fund.get("thermal_available_mw"))


def _market_frame(rows) -> pd.DataFrame:
    """Convert normalized hourly rows into the model's delivery-indexed context."""
    records = []
    for stamp, da, settle, released, outlook, demand, wind, solar, thermal in rows:
        records.append({
            **outlook, "delivery_utc": stamp, CLEAR: da,
            SETTLE: settle if released else None,
            "demand_mw": demand if released else None,
            "wind_mw": wind if released else None,
            "solar_mw": solar if released else None,
            "thermal_available_mw": thermal if released else None,
        })
    return indexed(pd.DataFrame(records)) if records else pd.DataFrame()


class LiveMarketStore:
    """Maintain live released hourly market/fundamentals, commodities, revisions and async refitting."""

    def __init__(
        self,
        db: sqlite3.Connection,
        history: pd.DataFrame,
        base_commodities: pd.DataFrame,
        base_revisions: pd.DataFrame,
    ):
        self._db = db
        self._history = history.copy()
        self._base_commodities = base_commodities.copy()
        self._base_revisions = base_revisions.copy()
        self._lock = threading.Lock()
        self._commodities = self._load_commodities_from_db()
        self._live_revisions = self._load_revisions_from_db()
        self._live_frame = self._load_live_from_db()
        self._context_frame = self._build_context(self._live_frame)
        self._active_model = self._fit_combined()
        self._fitted_live_count = int(self._live_frame[SETTLE].count()) if not self._live_frame.empty else 0
        self._refit_running = False
        self._last_comm_day: date | None = None
        self._backfilled = False
        self._last_history_revision: int | None = None

    def snapshot(self):
        """Return (model, commodities, recent_context) for zero-latency hot-path inference."""
        with self._lock:
            return self._active_model, self._commodities, self._context_frame

    def save_live_revisions(self, rev_df: pd.DataFrame) -> None:
        """Persist freshly computed live forecast revisions so future refits include them."""
        if rev_df is None or rev_df.empty:
            return
        for ts, row in rev_df.iterrows():
            key = ts.astimezone(timezone.utc).isoformat()
            payload = {k: (None if pd.isna(v) else float(v)) for k, v in row.items()}
            self._db.execute("""
                INSERT INTO live_revisions(delivery_utc, rev_json) VALUES (?, ?)
                ON CONFLICT(delivery_utc) DO UPDATE SET rev_json=excluded.rev_json
            """, (key, json.dumps(payload)))
        self._db.commit()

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

    def _load_revisions_from_db(self) -> pd.DataFrame:
        merged = self._base_revisions.copy()
        rows = self._db.execute("SELECT delivery_utc, rev_json FROM live_revisions").fetchall()
        if not rows:
            return merged
        recs = []
        for ts, js in rows:
            d = json.loads(js)
            d["delivery_utc"] = ts
            recs.append(d)
        ldf = pd.DataFrame(recs)
        ldf["delivery_utc"] = pd.to_datetime(ldf["delivery_utc"], utc=True)
        ldf = ldf.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc").sort_index()
        combined = pd.concat([merged, ldf], axis=0, sort=False)
        return combined[~combined.index.duplicated(keep="last")].sort_index()

    def _load_live_from_db(self) -> pd.DataFrame:
        rows = self._db.execute("""
            SELECT delivery_utc, day_ahead, settlement, realised_available, outlook_json,
                   demand_mw, wind_mw, solar_mw, thermal_available_mw
            FROM live_market
            WHERE voided_by IS NULL AND day_ahead IS NOT NULL
            ORDER BY delivery_utc
        """).fetchall()
        return _market_frame(
            (ts, da, settle, rel, json.loads(outlook), dem, wnd, sol, th)
            for ts, da, settle, rel, outlook, dem, wnd, sol, th in rows
        )

    def _build_context(self, live_frame: pd.DataFrame) -> pd.DataFrame:
        """Keep the latest 45 days of archive + live rows for instant O(1) lag-feature lookups."""
        tail_hist = self._history.tail(45 * 24)
        if live_frame is not None and not live_frame.empty:
            ctx = pd.concat([tail_hist, live_frame.tail(45 * 24)], axis=0, sort=False)
            return ctx[~ctx.index.duplicated(keep="last")].sort_index()
        return tail_hist

    def _fit_combined(
        self,
        live_frame: pd.DataFrame | None = None,
        commodities: pd.DataFrame | None = None,
        revisions: pd.DataFrame | None = None,
    ):
        lf = self._live_frame if live_frame is None else live_frame
        cm = self._commodities if commodities is None else commodities
        rv = self._live_revisions if revisions is None else revisions
        if lf is not None and not lf.empty:
            combined = pd.concat([self._history, lf], axis=0, sort=False)
            combined = combined[~combined.index.duplicated(keep="last")].sort_index()
        else:
            combined = self._history
        combined = attach_revisions(attach_commodities(combined, cm), rv)
        return fit_settlement(combined)

    def _upsert_round_data(self, payload: dict) -> int:
        days_voided = {str(d["delivery_day"]): d.get("voided_by") for d in payload.get("days", [])}
        inserted = 0
        for key, da, settle, rel, outlook, dem, wnd, sol, th in _round_market_rows(payload):
            day_str = key[:10]
            voided = days_voided.get(day_str)
            self._db.execute("""
                INSERT INTO live_market(delivery_utc, delivery_day, day_ahead, settlement,
                                        realised_available, voided_by, outlook_json,
                                        demand_mw, wind_mw, solar_mw, thermal_available_mw)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(delivery_utc) DO UPDATE SET
                    day_ahead=excluded.day_ahead, settlement=excluded.settlement,
                    realised_available=excluded.realised_available,
                    voided_by=excluded.voided_by, outlook_json=excluded.outlook_json,
                    demand_mw=COALESCE(excluded.demand_mw, live_market.demand_mw),
                    wind_mw=COALESCE(excluded.wind_mw, live_market.wind_mw),
                    solar_mw=COALESCE(excluded.solar_mw, live_market.solar_mw),
                    thermal_available_mw=COALESCE(excluded.thermal_available_mw, live_market.thermal_available_mw)
            """, (key, day_str, da, settle, rel, str(voided) if voided else None,
                  json.dumps(outlook, default=str),
                  dem, wnd, sol, th))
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
            rev_copy = self._live_revisions.copy()
            completed_count = int(live_copy[SETTLE].notna().sum()) if not live_copy.empty else 0
            if completed_count < self._fitted_live_count + 72:
                return
            self._refit_running = True

        def worker():
            try:
                t0 = time.monotonic()
                model = self._fit_combined(live_copy, comm_copy, rev_copy)
                with self._lock:
                    self._active_model = model
                    self._fitted_live_count = completed_count
                log(f"Refitted V3 model ({len(self._history)} archive + {completed_count} live hrs) in {time.monotonic() - t0:.2f}s")
            except Exception as error:
                log(f"Background refit failed: {error}")
            finally:
                with self._lock:
                    self._refit_running = False

        threading.Thread(target=worker, daemon=True, name="model-refit").start()

    def sync_cold_path(self, client, game: dict, delivery_day: date | None, deadline_mono: float | None) -> None:
        """Refresh live outcomes/fundamentals and commodity curves during the post-submission idle window."""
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

        # 1. Fetch latest 3 released days (market + realised_fundamentals + outlook).
        if has_budget():
            try:
                data = client.get_round_data()
                self._upsert_round_data(data)
            except APIError as error:
                if error.code not in {"feed_not_ready", "round_not_ready"}:
                    log(f"Live round-data sync error: {error.code or error.status_code}")

        # 2. Backfill any missing completed days or missing realised_fundamentals in 3-day chunks.
        if not self._backfilled and delivery_day is not None and has_budget():
            start_day = (self._history.index.max().normalize()).date()
            d = start_day
            finished = True
            while d < delivery_day:
                if not has_budget():
                    finished = False
                    break
                d_to = min(d + timedelta(days=3), delivery_day)
                count = self._db.execute("""
                    SELECT COUNT(*) FROM live_market
                    WHERE delivery_day >= ? AND delivery_day < ?
                      AND realised_available = 1 AND demand_mw IS NOT NULL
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

        # 3. Refresh gas, coal, CO2 curves once per new simulated delivery day.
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

        # Immediately update context_frame so the VERY NEXT round gets today's D-1 morning realised lags!
        new_comm = self._load_commodities_from_db()
        new_rev = self._load_revisions_from_db()
        new_live = self._load_live_from_db()
        new_ctx = self._build_context(new_live)
        with self._lock:
            self._commodities = new_comm
            self._live_revisions = new_rev
            self._live_frame = new_live
            self._context_frame = new_ctx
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


def _soft_fetch_revisions(client, delivery_day: date | None) -> pd.DataFrame | None:
    """Best-effort fetch of 1h/9h/17h forecast revisions for the open delivery day."""
    if delivery_day is None:
        return None
    try:
        payload = client.get_forecasts(delivery_from=delivery_day, delivery_to=delivery_day + timedelta(days=1))
        rows = payload.get("rows") or []
        return compute_revisions_from_rows(rows) if rows else None
    except Exception:
        return None


def _gate_context(payload: dict, brief: dict, game_id: str, round_id: str, cached: pd.DataFrame) -> pd.DataFrame:
    """Overlay same-gate market data on cached lags without putting SQLite on the quote path."""
    gate = brief["simulated_gate_at"]
    if (not isinstance(gate, datetime) or gate.tzinfo is None
            or str(payload.get("game_id")) != game_id or payload.get("as_of_simulated_at") != gate
            or str(payload.get("as_of_round_id")) != round_id):
        return cached
    voided_days = {str(d["delivery_day"]) for d in payload.get("days", []) if d.get("voided_by")}
    fresh = _market_frame(row for row in _round_market_rows(payload, gate) if row[0][:10] not in voided_days)
    if voided_days:
        cached = cached[~cached.index.strftime("%Y-%m-%d").isin(voided_days)]
    if fresh.empty:
        return cached
    return pd.concat([cached.loc[~cached.index.isin(fresh.index)], fresh], sort=False).sort_index()


@dataclass(frozen=True)
class Trial:
    """A time- and round-limited release trading at most one MW per product and side."""

    key: str
    max_rounds: int
    expires_at: int

    @classmethod
    def from_environment(cls):
        """Require all watchdog bounds together, or return None for regular trading."""
        names = ("SF_HACKATHON_TRIAL_ID", "SF_HACKATHON_TRIAL_MAX_ROUNDS", "SF_HACKATHON_TRIAL_EXPIRES_AT")
        if not any(name in os.environ for name in names):
            return None
        trial = cls(str(UUID(os.environ[names[0]])), int(os.environ[names[1]]), int(os.environ[names[2]]))
        if trial.max_rounds < 1 or trial.expires_at <= 0:
            raise ValueError("Invalid trial bounds")
        return trial

    def permits(self, db, round_id, pending):
        """Allow only owned retries or a free slot for a new book before expiry."""
        if time.time() >= self.expires_at or (STATE / "trials" / self.key / "stop").exists():
            return False
        if pending:
            return db.execute("SELECT 1 FROM trial_rounds WHERE trial_id=? AND round_id=?",
                              (self.key, round_id)).fetchone() is not None
        count, = db.execute("SELECT count(*) FROM trial_rounds WHERE trial_id=?", (self.key,)).fetchone()
        return count < self.max_rounds

    def check_previous_loss(self, db, client, current_round):
        """Recheck released trial P&L before reserving another round; fail closed on missing results."""
        # Historic scores come from the local results collector. Refresh only the newest
        # previous receipt at the next gate, keeping market API work constant per decision.
        previous = db.execute("""
            SELECT t.round_id, r.evidence FROM trial_rounds t JOIN rounds r USING(round_id)
            WHERE t.trial_id=? AND t.round_id != ? AND r.state='accepted'
            ORDER BY t.rowid DESC LIMIT 1
        """, (self.key, current_round)).fetchone()
        if previous is None:
            return True
        prior_id, evidence = previous
        cash, = db.execute("""
            SELECT COALESCE(SUM(json_extract(s.data,'$.score.released_pnl_eur')),0.0)
            FROM trial_rounds t JOIN rounds r USING(round_id) JOIN results s USING(round_id)
            WHERE t.trial_id=? AND t.round_id NOT IN (?, ?) AND r.state='accepted'
              AND json_extract(s.data,'$.voided_by') IS NULL
              AND json_extract(s.data,'$.revision')=json_extract(r.evidence,'$.revision')
        """, (self.key, current_round, prior_id)).fetchone()
        result = client.get_team_results(prior_id)
        if not result.get("voided_by"):
            score = result.get("score") or {}
            if score.get("released_pnl_eur") is None or result.get("revision") != json.loads(evidence)["revision"]:
                return False
            cash += float(score["released_pnl_eur"])
        threshold = float(os.environ.get("SF_HACKATHON_TRIAL_LOSS_EUR", "250"))
        if not 0 < threshold < float("inf") or not cash > -threshold:
            (STATE / "trials" / self.key / "stop").write_text(f"Released trial P&L {cash:.2f} EUR")
            return False
        return True

    def brief(self, brief):
        """Intersect both economic caps with the trial's one-MW hourly limit."""
        caps = brief["order_constraints"].copy()
        for side in ("buy", "sell"):
            key = f"max_{side}_mw_per_product"
            caps[key] = min(float(caps[key]), 1.0)
        return {**brief, "order_constraints": caps}


def play(client, db: sqlite3.Connection, game_id: str, round_id: str, delivery_day: date | None,
         store: LiveMarketStore, deadline_mono: float, executor: ThreadPoolExecutor, trial: Trial | None = None) -> None:
    """Prepare at most one complete book for this round and retry only its persisted request."""
    row = db.execute("SELECT state, payload FROM rounds WHERE round_id=?", (round_id,)).fetchone()
    if trial:
        if not trial.permits(db, round_id, pending=bool(row)):
            return
        deadline_mono = min(deadline_mono, time.monotonic() + trial.expires_at - time.time())
    if row:
        if row[0] != "pending":
            return
        request = restore(row[1])
        if not reconcile(db, client, round_id, request, closed=False):
            return
    else:
        # Fetch required book inputs and best-effort gate data within the four-request team limit.
        fut_brief = executor.submit(_call_with_deadline, lambda: client.get_round_brief(round_id), deadline_mono, retry_not_ready=True)
        fut_book = executor.submit(_call_with_deadline, lambda: client.get_orders(round_id), deadline_mono, retry_not_ready=False)
        fut_market = (
            executor.submit(client.get_round_data, delivery_from=delivery_day - timedelta(days=2), delivery_to=delivery_day)
            if delivery_day is not None and (deadline_mono - time.monotonic()) > 3.0 else None
        )
        fut_rev = (
            executor.submit(_soft_fetch_revisions, client, delivery_day)
            if (deadline_mono - time.monotonic()) > 6.0 else None
        )
        brief = fut_brief.result()
        book = fut_book.result()
        optional = [future for future in (fut_market, fut_rev) if future is not None]
        done, pending = wait(optional, timeout=max(0.0, min(2.0, deadline_mono - time.monotonic() - 3.0)))
        for future in pending:
            future.cancel()
        live_rev = None
        if fut_rev in done:
            live_rev = fut_rev.result()

        if str(brief.get("round_id", round_id)) != round_id or str(brief.get("game_id", game_id)) != game_id:
            raise ValueError("Brief identifier mismatch")
        if str(book["round_id"]) != round_id or str(book["game_id"]) != game_id:
            raise ValueError("Book identifier mismatch")

        registration = (book.get("submission") or {}).get("submission_id") == REGISTRATION_ID
        if book.get("voided_by") or book["orders"] or (book["revision"] != 0 and not registration):
            record(db, round_id, "existing_book", evidence=book)
            log(f"Round {round_id} already has a team book at revision {book['revision']}")
            return

        if trial:
            if not trial.check_previous_loss(db, client, round_id):
                return
            brief = trial.brief(brief)
        model, commodities, cached_context = store.snapshot()
        context = cached_context
        if fut_market in done:
            try:
                context = _gate_context(fut_market.result(), brief, game_id, round_id, context)
            except (APIError, KeyError, TypeError, ValueError):
                pass
        if context is cached_context:
            log(f"Round {round_id} uses cached market data at the gate")
        try:
            orders = validate_orders(
                brief,
                plan_orders(model, brief, commodities, history_context=context, revisions=live_rev),
            )
        except (KeyError, TypeError, ValueError) as error:
            record(db, round_id, "invalid_plan", evidence={"reason": str(error)})
            log(f"Skipped round {round_id}: invalid brief or order plan ({error})")
            return
        if not orders:
            record(db, round_id, "no_orders")
            log(f"Round {round_id} has no eligible orders")
            return
        request = SubmissionRequest(book["revision"], tuple(orders))
        if trial:
            if not trial.permits(db, round_id, pending=False):
                return
            db.execute("INSERT INTO trial_rounds VALUES (?, ?)", (trial.key, round_id))
        record(db, round_id, "pending", payload=request.to_json())
        if live_rev is not None and not live_rev.empty:
            try:
                store.save_live_revisions(live_rev)
            except sqlite3.Error:
                pass

    if (deadline_mono - time.monotonic()) <= SUBMIT_MARGIN:
        log(f"Round {round_id} missed submit margin ({deadline_mono - time.monotonic():.2f}s left)")
        return
    try:
        def send():
            if trial and not trial.permits(db, round_id, pending=True):
                return None
            return client.submit_orders(round_id, request)
        receipt = _call_with_deadline(
            send,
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
    if receipt is None:
        return
    record(db, round_id, "accepted", evidence=receipt)
    total_buy = sum(o.volume_mw for o in request.orders if o.side == "buy")
    total_sell = sum(o.volume_mw for o in request.orders if o.side == "sell")
    log(f"Accepted round {round_id}, rev {receipt['revision']}, {len(request.orders)} orders "
        f"(buy {total_buy:.1f} MW / sell {total_sell:.1f} MW, {deadline_mono - time.monotonic():.1f}s left)")


def run(client, db: sqlite3.Connection) -> None:
    """Trade each open round until the game ends or the process receives a stop signal."""
    trial = Trial.from_environment()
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
    revisions = load_revisions(summary.destination)
    store = LiveMarketStore(db, history, commodities, revisions)
    log(f"Loaded V4 ({len(history)} archive + {store._fitted_live_count} live hrs, {len(revisions)} rev hrs) for game {game_id}")

    with ThreadPoolExecutor(max_workers=4) as executor:
        while True:
            delay = POLL_IDLE
            try:
                started = time.monotonic()
                status = client.get_game_status()
                if trial:
                    (STATE / "trials" / trial.key / "heartbeat").touch()
                game, current = status["game"], status.get("current_round")
                round_id = str(current["id"]) if current else ""
                delivery_day = current.get("delivery_day") if current else None
                deadline_mono = round_deadline_mono(status, started)

                if eligible(status, game_id, round_id, deadline_mono, ENTRY_MARGIN):
                    play(client, db, game_id, round_id, delivery_day, store, deadline_mono, executor, trial)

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
