"""Run the V6 live trader with incremental pre-gate D-1 ingestion, WAL storage and sub-second refitting."""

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
ENTRY_MARGIN = 1.5  # Seconds required to begin preparing a round.
SUBMIT_MARGIN = 0.7  # Seconds required to send a prepared PUT.
POLL_IDLE = 0.5  # Fast polling between rounds for 60s -> 30s -> 20s cadence.
CONTEXT_DAYS = 90  # Keep 90 days in hot-path context for multi-horizon (5/12/25d) crowd EWMA.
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
        self._own_fills = self._load_own_fills_from_db()
        self._commodities = self._load_commodities_from_db()
        self._live_revisions = self._load_revisions_from_db()
        self._live_frame = self._load_live_from_db()
        self._context_frame = self._build_context(self._live_frame)
        self._active_model = self._fit_combined()
        self._fitted_live_count = int(self._live_frame[SETTLE].notna().sum()) if not self._live_frame.empty else 0
        self._refit_running = False
        self._last_comm_day: date | None = None
        self._backfilled = False
        self._last_history_revision: int | None = None

    def snapshot(self):
        """Return (model, commodities, recent_context) for zero-latency hot-path inference."""
        with self._lock:
            return self._active_model, self._commodities, self._context_frame

    def _rows_from_payload(self, payload: dict) -> pd.DataFrame:
        """Convert a single get_round_data() payload into an indexed hourly DataFrame without full DB reload."""
        days_voided = {str(d["delivery_day"]): d.get("voided_by") for d in payload.get("days", [])}
        outlook_by_ts = {}
        for row in payload.get("outlook", []):
            ts = row.get("delivery_start") or row.get("delivery_utc")
            if ts is not None:
                key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
                outlook_by_ts[key] = {k: v for k, v in row.items() if k not in {"delivery_start", "delivery_end"}}
        fund_by_ts = {}
        for row in payload.get("realised_fundamentals", []):
            ts = row.get("delivery_start")
            if ts is not None:
                key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
                fund_by_ts[key] = row
        own_by_ts = {}
        for row in payload.get("own_results", []):
            ts = row.get("delivery_start") or row.get("delivery_utc")
            if ts is not None:
                key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
                val = row.get("net_energy_mwh")
                if val is not None:
                    own_by_ts[key] = float(val)
        records = []
        for row in payload.get("market", []):
            ts = row.get("delivery_start")
            if ts is None:
                continue
            key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
            if days_voided.get(key[:10]) is not None:
                continue
            da = row.get("day_ahead_price_eur_mwh")
            outlook = outlook_by_ts.get(key)
            if da is None or not outlook:
                continue
            rec = dict(outlook)
            rec["delivery_utc"] = key
            rec[CLEAR] = float(da)
            rel = bool(row.get("realised_available"))
            settle = row.get("settlement_price_eur_mwh")
            rec[SETTLE] = float(settle) if (rel and settle is not None) else float("nan")
            fund = fund_by_ts.get(key) or {}
            for col in ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"):
                val = fund.get(col)
                rec[col] = float(val) if val is not None else float("nan")
            rec["own_net_mw"] = own_by_ts.get(key, float("nan"))
            records.append(rec)
        if not records:
            return pd.DataFrame()
        df = pd.DataFrame(records)
        df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
        return df.drop_duplicates(subset=["delivery_utc"], keep="last").set_index("delivery_utc").sort_index()

    def ingest_hot_round_data(self, payload: dict | None) -> None:
        """Incrementally fold fresh D-1 released market, fundamentals & own_results into hot-path context in <5ms."""
        if not payload:
            return
        if self._upsert_round_data(payload) > 0:
            delta = self._rows_from_payload(payload)
            if delta.empty:
                return
            with self._lock:
                if self._live_frame is not None and not self._live_frame.empty:
                    # Preserve previously known own_net_mw when payload omits own_results for a timestamp.
                    if "own_net_mw" in self._live_frame.columns:
                        prev_own = self._live_frame["own_net_mw"].reindex(delta.index)
                        delta["own_net_mw"] = delta["own_net_mw"].combine_first(prev_own).fillna(0.0)
                    else:
                        delta["own_net_mw"] = delta["own_net_mw"].fillna(0.0)
                    merged = pd.concat([self._live_frame, delta], axis=0, sort=False)
                    new_live = merged[~merged.index.duplicated(keep="last")].sort_index()
                else:
                    delta["own_net_mw"] = delta["own_net_mw"].fillna(0.0)
                    new_live = delta
                self._live_frame = new_live
                self._context_frame = self._build_context(new_live)
            self._schedule_refit()

    def record_own_result(self, result: dict | None) -> None:
        """Incrementally fold one newly settled round's signed fills into memory without scanning SQLite."""
        if not isinstance(result, dict):
            return
        updates: dict[pd.Timestamp, float] = {}
        for o in result.get("orders") or []:
            ts_raw = o.get("delivery_utc") or o.get("delivery_start")
            if not ts_raw:
                continue
            ts = pd.Timestamp(ts_raw)
            ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
            updates[ts] = updates.get(ts, 0.0) + float(o.get("energy_mwh") or 0.0)
        if not updates:
            return
        with self._lock:
            self._own_fills.update(updates)
            if self._live_frame is not None and not self._live_frame.empty:
                if "own_net_mw" not in self._live_frame.columns:
                    self._live_frame["own_net_mw"] = 0.0
                for ts, val in updates.items():
                    if ts in self._live_frame.index:
                        self._live_frame.at[ts, "own_net_mw"] = val
                self._context_frame = self._build_context(self._live_frame)

    def save_live_revisions(self, rev_df: pd.DataFrame) -> None:
        """Persist freshly computed live forecast revisions to SQLite and in-memory cache."""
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
        with self._lock:
            if self._live_revisions is not None and not self._live_revisions.empty:
                merged = pd.concat([self._live_revisions, rev_df], axis=0, sort=False)
                self._live_revisions = merged[~merged.index.duplicated(keep="last")].sort_index()
            else:
                self._live_revisions = rev_df.copy()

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

    def _load_own_fills_from_db(self) -> dict[pd.Timestamp, float]:
        """Load our team's settled signed net MWh per UTC hour from the local results table."""
        fills: dict[pd.Timestamp, float] = {}
        try:
            rows = self._db.execute("SELECT data FROM results WHERE data IS NOT NULL").fetchall()
        except sqlite3.Error:
            return fills
        for (dat,) in rows:
            try:
                payload = json.loads(dat)
            except (TypeError, ValueError):
                continue
            if not isinstance(payload, dict):
                continue
            for o in payload.get("orders") or []:
                ts_raw = o.get("delivery_utc") or o.get("delivery_start")
                if not ts_raw:
                    continue
                ts = pd.Timestamp(ts_raw)
                ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                fills[ts] = fills.get(ts, 0.0) + float(o.get("energy_mwh") or 0.0)
        return fills

    def _load_live_from_db(self) -> pd.DataFrame:
        rows = self._db.execute("""
            SELECT delivery_utc, day_ahead, settlement, realised_available, outlook_json,
                   demand_mw, wind_mw, solar_mw, thermal_available_mw
            FROM live_market
            WHERE voided_by IS NULL AND day_ahead IS NOT NULL
            ORDER BY delivery_utc
        """).fetchall()
        if not rows:
            return pd.DataFrame()
        own_fills = self._own_fills
        records = []
        for ts, da, settle, rel, outlook_json, dem, wnd, sol, th in rows:
            rec = json.loads(outlook_json)
            rec["delivery_utc"] = ts
            rec[CLEAR] = float(da)
            rec[SETTLE] = float(settle) if (rel and settle is not None) else float("nan")
            rec["demand_mw"] = float(dem) if (rel and dem is not None) else float("nan")
            rec["wind_mw"] = float(wnd) if (rel and wnd is not None) else float("nan")
            rec["solar_mw"] = float(sol) if (rel and sol is not None) else float("nan")
            rec["thermal_available_mw"] = float(th) if (rel and th is not None) else float("nan")
            records.append(rec)
        df = pd.DataFrame(records)
        df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
        df = df.drop_duplicates(subset=["delivery_utc"], keep="last").set_index("delivery_utc").sort_index()
        df["own_net_mw"] = pd.Series(own_fills, dtype=float).reindex(df.index).fillna(0.0) if own_fills else 0.0
        return df

    def _build_context(self, live_frame: pd.DataFrame) -> pd.DataFrame:
        """Keep the latest 45 days of archive + live rows for instant 30-day physical lag lookups."""
        n_rows = CONTEXT_DAYS * 24
        tail_hist = self._history.tail(n_rows)
        if live_frame is not None and not live_frame.empty:
            ctx = pd.concat([tail_hist, live_frame.tail(n_rows)], axis=0, sort=False)
            return ctx[~ctx.index.duplicated(keep="last")].sort_index().tail(n_rows)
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
        outlook_by_ts = {}
        for row in payload.get("outlook", []):
            ts = row.get("delivery_start") or row.get("delivery_utc")
            if ts is not None:
                key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
                outlook_by_ts[key] = {k: v for k, v in row.items() if k not in {"delivery_start", "delivery_end"}}
        fund_by_ts = {}
        for row in payload.get("realised_fundamentals", []):
            ts = row.get("delivery_start")
            if ts is not None:
                key = ts.astimezone(timezone.utc).isoformat() if isinstance(ts, datetime) else str(ts)
                fund_by_ts[key] = row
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
            fund = fund_by_ts.get(key) or {}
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
                  fund.get("demand_mw"), fund.get("wind_mw"),
                  fund.get("solar_mw"), fund.get("thermal_available_mw")))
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
            # V6 refits in <0.2s, so refreshing every 24 newly completed hours keeps Orth4 sharp with zero GIL lag.
            if completed_count < self._fitted_live_count + 24:
                return
            self._refit_running = True

        def worker():
            try:
                t0 = time.monotonic()
                model = self._fit_combined(live_copy, comm_copy, rev_copy)
                with self._lock:
                    self._active_model = model
                    self._fitted_live_count = completed_count
                log(f"Refitted V11 Sniper model ({len(self._history)} archive + {completed_count} live hrs, "
                    f"{model.train_180_days}d 180MW, {model.train_rev_days}d rev) in {time.monotonic() - t0:.2f}s")
            except Exception as error:
                log(f"Background refit failed: {error}")
            finally:
                with self._lock:
                    self._refit_running = False

        threading.Thread(target=worker, daemon=True, name="model-refit").start()

    def sync_cold_path(self, client, game: dict, delivery_day: date | None, deadline_mono: float | None) -> None:
        """Backfill missing days and refresh gas/coal/CO2 curves only when idle with >=5s left; reload only if dirty."""
        if deadline_mono is None or (deadline_mono - time.monotonic()) < 5.0:
            return

        def has_budget() -> bool:
            return (deadline_mono - time.monotonic()) > 4.5

        revision = game.get("history_revision")
        if self._last_history_revision is not None and revision != self._last_history_revision:
            try:
                rec = client.get_recoveries()
                log(f"History revision changed {self._last_history_revision} -> {revision}; recoveries={len(rec.get('recoveries', []))}")
                self._backfilled = False
            except APIError as error:
                log(f"Recovery check failed: {error.code or error.status_code}")
        self._last_history_revision = revision

        live_dirty = False
        comm_dirty = False

        # 1. Paced backfill of any missing completed days or missing realised_fundamentals in 3-day chunks.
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
                        if self._upsert_round_data(chunk) > 0:
                            live_dirty = True
                        time.sleep(0.25)  # Stay cleanly below 5 market-data req/s team budget.
                    except APIError as error:
                        log(f"Backfill {d}..{d_to} error: {error.code or error.status_code}")
                        finished = False
                        break
                d = d_to
            self._backfilled = finished

        # 2. Refresh gas, coal, CO2 curves once per new simulated delivery day (paced).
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
                    comm_dirty = True
                    time.sleep(0.20)
                except APIError as error:
                    log(f"Commodity {comm} sync error: {error.code or error.status_code}")
                    updated_all = False
            if updated_all:
                self._last_comm_day = delivery_day

        if comm_dirty:
            new_comm = self._load_commodities_from_db()
            with self._lock:
                self._commodities = new_comm
        if live_dirty:
            new_live = self._load_live_from_db()
            new_ctx = self._build_context(new_live)
            with self._lock:
                self._live_frame = new_live
                self._context_frame = new_ctx
        if live_dirty or comm_dirty:
            self._schedule_refit()


def collect_result(
    db: sqlite3.Connection,
    client,
    game: dict,
    open_id: str,
    store: LiveMarketStore | None = None,
) -> None:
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
        if store is not None:
            store.record_own_result(result)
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


def _soft_fetch_round_data(client) -> dict | None:
    """Best-effort fetch of latest 3 released days (D-1 DA + D-1 morning realised fundamentals)."""
    try:
        return client.get_round_data()
    except Exception:
        return None


def _soft_fetch_outage_notices(client, delivery_day: date | None) -> list[dict] | None:
    """Best-effort fetch of thermal outage notices covering [D-2, D+1) for planned extension overhang."""
    if delivery_day is None:
        return None
    try:
        payload = client.get_outage_notices(
            delivery_from=delivery_day - timedelta(days=2),
            delivery_to=delivery_day + timedelta(days=1),
        )
        return payload.get("rows") or []
    except Exception:
        return None


def play(client, db: sqlite3.Connection, game_id: str, round_id: str, delivery_day: date | None,
         store: LiveMarketStore, deadline_mono: float, executor: ThreadPoolExecutor) -> None:
    """Prepare at most one complete book for this round using fresh pre-gate D-1 data, revisions and notices."""
    row = db.execute("SELECT state, payload FROM rounds WHERE round_id=?", (round_id,)).fetchone()
    if row:
        if row[0] != "pending":
            return
        request = restore(row[1])
        if not reconcile(db, client, round_id, request, closed=False):
            return
    else:
        # Step 1: Fetch brief, book, fresh D-1 data AND forecast revisions concurrently (4 in flight, exact cap).
        fut_brief = executor.submit(_call_with_deadline, lambda: client.get_round_brief(round_id), deadline_mono, retry_not_ready=True)
        fut_book = executor.submit(_call_with_deadline, lambda: client.get_orders(round_id), deadline_mono, retry_not_ready=False)
        fut_data = (
            executor.submit(_soft_fetch_round_data, client)
            if (deadline_mono - time.monotonic()) > 4.0 else None
        )
        fut_rev = (
            executor.submit(_soft_fetch_revisions, client, delivery_day)
            if (deadline_mono - time.monotonic()) > 4.0 else None
        )
        brief = fut_brief.result()
        book = fut_book.result()

        # Step 2: Launch fast outage-notices fetch (~0.07s) while ingesting D-1 data and revisions.
        fut_notices = (
            executor.submit(_soft_fetch_outage_notices, client, delivery_day)
            if (deadline_mono - time.monotonic()) > 3.5 else None
        )
        if fut_data is not None:
            try:
                wait_data = max(0.2, min(1.5, deadline_mono - time.monotonic() - 2.5))
                store.ingest_hot_round_data(fut_data.result(timeout=wait_data))
            except Exception:
                pass
        live_rev = None
        if fut_rev is not None:
            try:
                wait_rev = max(0.2, min(1.5, deadline_mono - time.monotonic() - 2.5))
                live_rev = fut_rev.result(timeout=wait_rev)
            except Exception:
                live_rev = None
        live_notices = None
        if fut_notices is not None:
            try:
                wait_nt = max(0.15, min(0.8, deadline_mono - time.monotonic() - 2.2))
                live_notices = fut_notices.result(timeout=wait_nt)
            except Exception:
                live_notices = None

        if str(brief.get("round_id", round_id)) != round_id or str(brief.get("game_id", game_id)) != game_id:
            raise ValueError("Brief identifier mismatch")
        if str(book["round_id"]) != round_id or str(book["game_id"]) != game_id:
            raise ValueError("Book identifier mismatch")

        if live_rev is not None and not live_rev.empty:
            try:
                store.save_live_revisions(live_rev)
            except sqlite3.Error:
                pass

        registration = (book.get("submission") or {}).get("submission_id") == REGISTRATION_ID
        if book.get("voided_by") or book["orders"] or (book["revision"] != 0 and not registration):
            record(db, round_id, "existing_book", evidence=book)
            log(f"Round {round_id} already has a team book at revision {book['revision']}")
            return

        model, commodities, context = store.snapshot()
        try:
            orders = validate_orders(
                brief,
                plan_orders(
                    model,
                    brief,
                    commodities,
                    history_context=context,
                    revisions=live_rev,
                    outage_notices=live_notices,
                ),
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
    revisions = load_revisions(summary.destination)
    store = LiveMarketStore(db, history, commodities, revisions)
    log(f"Loaded V11 Sniper ({len(history)} archive + {store._fitted_live_count} live hrs, "
        f"{store._active_model.train_180_days}d 180MW, {store._active_model.train_rev_days}d rev) for game {game_id}")

    with ThreadPoolExecutor(max_workers=4) as executor:
        while True:
            delay = POLL_IDLE
            try:
                started = time.monotonic()
                status = client.get_game_status()
                game, current = status["game"], status.get("current_round")
                round_id = str(current["id"]) if current else ""
                delivery_day = current.get("delivery_day") if current else None
                deadline_mono = round_deadline_mono(status, started)

                if eligible(status, game_id, round_id, deadline_mono, ENTRY_MARGIN):
                    play(client, db, game_id, round_id, delivery_day, store, deadline_mono, executor)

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
                        collect_result(db, client, game, open_id, store)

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
                        delay = max(0.3, min(2.0, rem_now - 0.5))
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
