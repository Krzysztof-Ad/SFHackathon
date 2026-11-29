"""Evaluate the pre-registered full-book choice from local, gate-stamped archives."""

import argparse
import hashlib
import json
import sqlite3
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DAY = pd.Timedelta(days=1)
LEADERS = ["aLLMighty aLLMonds", "gex", "Els Quantre Fantàstics"]
TEAM = "2Good2BeTrue"
FEATURES = ["field_fraction", "leader_fraction", "physical_spread"]
LAST_TRAIN = pd.Timestamp("2026-02-16", tz="UTC")


def digest(raw):
    """Return the SHA-256 digest for archived bytes."""
    return hashlib.sha256(raw).hexdigest()


def board_window(board, day, deadline):
    """Get point-in-time rival gains from four noon snapshots ending D−2."""
    panels, refs = [], []
    for lag in (5, 4, 3, 2):
        date = day - lag * DAY
        raw = (board / f"{date.date()}.json").read_bytes()
        data = json.loads(raw)
        if (
            pd.Timestamp(data["as_of_simulated_at"]) != date + DAY / 2
            or pd.Timestamp(data["server_time"]) >= deadline
            or data["history_revision"] != 0
            or data["frozen_at"] is not None
        ):
            raise ValueError("Invalid standing cutoff")
        panels.append({e["team_name"]: e["released_pnl_eur"] for e in data["entries"]})
        refs.append(digest(raw))
    panel = pd.DataFrame(panels).drop(columns=TEAM)
    if panel.shape != (4, 20) or not np.isfinite(panel.to_numpy()).all():
        raise ValueError("Incomplete rivals")
    gains = panel.diff().iloc[1:].gt(0)
    return gains.mean(axis=1).mean(), gains.iloc[-1][LEADERS].mean(), refs


def features(day, board, forward):
    """Read the day's sealed physical spread and old board returns available before its gate closed."""
    receipt = json.loads((forward / f"{day.date()}.json").read_bytes())
    deadline = pd.Timestamp(receipt["deadline"])
    raw = (forward / f"forecast-{day.date()}.parquet").read_bytes()
    forecast = pd.read_parquet(BytesIO(raw))
    if (
        digest(raw) != receipt["forecast_sha256"]
        or pd.Timestamp(receipt["gate"]) != day - DAY / 2
        or pd.Timestamp(receipt["server_after_book"]) >= deadline
        or pd.Timestamp(receipt["model"]["end_exclusive"]) >= day - DAY / 2
        or not forecast.index.equals(pd.date_range(day, periods=24, freq="h"))
        or not np.isfinite(forecast.physical_spread).all()
    ):
        raise ValueError("Invalid sealed physical forecast")
    breadth, leaders, refs = board_window(board, day, deadline)
    return [breadth, leaders, forecast.physical_spread.mean()], receipt, refs


def train_panel(args):
    """Build matched complete daily labels and record input gaps explicitly."""
    hours = pd.read_csv(args.output / "hours.csv", index_col="hour", parse_dates=True)[
        ["v3", "v5", "changed"]
    ]
    days = hours.groupby(hours.index.normalize()).sum()
    days = days.loc[hours.groupby(hours.index.normalize()).size().eq(24)]
    days = days.loc[pd.Timestamp("2025-10-03", tz="UTC") : LAST_TRAIN]
    rows = []
    for day in days.index:
        try:
            vals, _, _ = features(day, args.board, args.forward)
            rows.append(vals + [""])
        except (ValueError, FileNotFoundError) as exc:
            rows.append([np.nan] * 3 + [str(exc)])
    return days.join(pd.DataFrame(rows, columns=FEATURES + ["gap"], index=days.index))


def predict(training, day, values):
    """Estimate V5 win probability and a smoothed expanding base rate from published days."""
    past = training.loc[: min(day - 3 * DAY, LAST_TRAIN)].dropna(subset=FEATURES)
    target = past.v5 > past.v3
    base = (target.sum() + 1) / (len(target) + 2)
    if len(past) < 30 or len(target.unique()) < 2 or not np.isfinite(values).all():
        return np.nan, base, len(past)
    model = make_pipeline(StandardScaler(), LogisticRegression(C=0.25))
    model.fit(past[FEATURES].to_numpy(), target)
    return model.predict_proba([values])[0, 1], base, len(past)


def native_receipt(args, day, physical):
    """Read the gate-stamped pinned book, including a native live acceptance outside trials."""
    rid = physical["round_id"]
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute(
            "SELECT payload,evidence FROM rounds WHERE round_id=? AND state='accepted'",
            (rid,),
        ).fetchone()
        trial = db.execute(
            "SELECT 1 FROM trial_rounds WHERE round_id=?", (rid,)
        ).fetchone()
    if not row or trial:
        return (args.native / f"ladders-{day.date()}.json").read_bytes()
    payload, evidence = map(json.loads, row)
    return json.dumps(
        dict(
            full_v3=payload["orders"],
            accepted_at=evidence["accepted_at"],
            round_id=rid,
            logged_deadline=physical["deadline"],
        )
    ).encode()


def selected_book(chosen, phys, native):
    """Return the ordered hourly/rung grid of buy, sell and MW for the chosen book."""
    if chosen == "v5":
        book = pd.read_parquet(BytesIO(phys))[["buy", "sell", "mw"]]
    else:
        orders = pd.DataFrame(native["full_v3"])
        buys = orders[orders.side.eq("buy")].sort_values(
            ["delivery_utc", "price_eur_mwh"], ascending=[True, False]
        )
        sells = orders[orders.side.eq("sell")].sort_values(
            ["delivery_utc", "price_eur_mwh"]
        )
        if not buys.volume_mw.eq(6).all() or not sells.volume_mw.eq(6).all():
            raise ValueError("Invalid native volumes")
        book = pd.DataFrame(
            dict(
                buy=buys.price_eur_mwh.to_numpy(),
                sell=sells.price_eur_mwh.to_numpy(),
                mw=6.0,
            )
        )
    if len(book) != 240 or not np.isfinite(book.to_numpy()).all():
        raise ValueError("Invalid quotes")
    return book


def capture(args, training):
    """Seal a local chosen book while its source round is open, or record the expired gate."""
    output = args.output / "forward"
    output.mkdir(exist_ok=True)
    for day in pd.date_range("2026-02-28", "2026-03-03", tz="UTC"):
        out = output / f"{day.date()}.json"
        while not out.exists():
            try:
                vals, v5, refs = features(day, args.board, args.forward)
                levels = native_receipt(args, day, v5)
                native = json.loads(levels)
                phys = (
                    args.forward / f"orders-no-trail-{day.date()}.parquet"
                ).read_bytes()
                if (
                    native["round_id"] != v5["round_id"]
                    or pd.Timestamp(native["logged_deadline"])
                    != pd.Timestamp(v5["deadline"])
                    or pd.Timestamp(native["accepted_at"])
                    >= pd.Timestamp(v5["deadline"])
                    or digest(phys) != v5["no_trail_sha256"]
                ):
                    raise ValueError("Invalid source books")
                prob, base, n = predict(training, day, vals)
                chosen = "v5" if prob > 0.5 else "v3"
                book = selected_book(chosen, phys, native)
                now = pd.Timestamp.now(tz="UTC")
                if now >= pd.Timestamp(v5["deadline"]):
                    raise ValueError("Missed deadline")
                record = dict(
                    day=str(day.date()),
                    chosen=chosen,
                    probability=prob,
                    base=base,
                    n=n,
                    features=vals,
                    board_sha256=refs,
                    native_sha256=digest(levels),
                    v5_sha256=digest(phys),
                    round=v5["round_id"],
                    gate=v5["gate"],
                    deadline=v5["deadline"],
                    local_utc=now.isoformat(),
                    forecast_sha256=v5["forecast_sha256"],
                    quote_columns=["buy", "sell", "mw"],
                    quotes=book.to_numpy().tolist(),
                )
                with out.open("x") as file:
                    json.dump(record, file, allow_nan=False)
                print(day.date(), chosen, prob, now, flush=True)
            except (FileNotFoundError, ValueError) as exc:
                receipts = sorted(args.forward.glob("20??-??-??.json"))
                if receipts and receipts[-1].stem > str(day.date()):
                    out.write_text(json.dumps(dict(day=str(day.date()), gap=str(exc))))
                    break
                time.sleep(0.25)


def verify_captures(args, training):
    """Reproduce each original forecast and compare every frozen price and MW with both source receipts."""
    for path in sorted((args.output / "forward").glob("*.json")):
        record = json.loads(path.read_bytes())
        if "gap" in record:
            continue
        day = pd.Timestamp(record["day"], tz="UTC")
        vals, receipt, refs = features(day, args.board, args.forward)
        prob, base, n = predict(training, day, vals)
        native_bytes = native_receipt(args, day, receipt)
        phys = (args.forward / f"orders-no-trail-{day.date()}.parquet").read_bytes()
        chosen = "v5" if prob > 0.5 else "v3"
        quotes = (
            selected_book(chosen, phys, json.loads(native_bytes)).to_numpy().tolist()
        )
        if not (
            record["round"] == receipt["round_id"]
            and receipt["no_trail_sha256"] == digest(phys) == record["v5_sha256"]
            and receipt["forecast_sha256"] == record["forecast_sha256"]
            and digest(native_bytes) == record["native_sha256"]
            and refs == record["board_sha256"]
            and record["n"] == n
            and record["chosen"] == chosen
            and np.allclose(
                [prob, base],
                [record["probability"], record["base"]],
                atol=1e-12,
                rtol=0,
            )
            and pd.Timestamp(receipt["server_after_book"])
            <= pd.Timestamp(record["local_utc"])
            < pd.Timestamp(record["deadline"])
            == pd.Timestamp(receipt["deadline"])
            and record["quotes"] == quotes
        ):
            raise ValueError(f"Prospective receipt mismatch for {day.date()}")
        print(day.date(), chosen, len(quotes) * 2, "quotes verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--board", type=Path, default=Path("/private/tmp/sfh-top3-board")
    )
    parser.add_argument(
        "--forward", type=Path, default=Path("/private/tmp/sfh-thermal-gate/v5/forward")
    )
    parser.add_argument(
        "--native",
        type=Path,
        default=Path("/private/tmp/sfh-thermal-gate/buffer180-fixed/router/native"),
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    parser.add_argument("--output", type=Path, default=Path(__file__).parent)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    training = train_panel(args)
    if args.capture:
        capture(args, training)
    elif args.verify:
        verify_captures(args, training)
    else:
        forecasts = [
            predict(training, d, r[FEATURES].to_numpy(dtype=float))
            for d, r in training.iterrows()
        ]
        training[["probability", "base", "n"]] = forecasts
        training.to_csv(
            args.output / "historical.csv", index_label="delivery", float_format="%.9f"
        )
