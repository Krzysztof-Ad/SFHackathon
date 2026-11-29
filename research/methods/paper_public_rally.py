"""Replay pre-open public rallies with native prices and half-sized sell orders."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from paper_v3_physical_ladders import native_reference
from score_wider_phase import (CURVES, LEDGER, arrays, fill_bounds, keys, ledger_round,
                               normalize_prices, order_frame, validate_reinsertion)

START, SPLIT = "2025-10-01", "2025-11-16"
TEAM = "2Good2BeTrue"
POLICIES = ("native", "rally", "inverse", "direct1", "lag_two", "unverified_d1")


def load(path):
    """Read a locally preserved JSON receipt."""
    return json.loads(path.read_text())


def digest(path):
    """Return the SHA-256 of a source artifact."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive(directory):
    """Read historical snapshots and any append-only observations with paired server status."""
    snapshots = [(load(p), None) for p in directory.glob("????-??-??.json")]
    paired = directory / "observations.jsonl"
    if paired.exists():
        for line in paired.read_text().splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            snapshots.append((row["board"], row["status"]))
    return snapshots


def gates(paper, available):
    """Pin actual open if status observed it; otherwise use the scheduled earliest opening."""
    deadline = pd.Timestamp(paper["logged_deadline"])
    candidate = [
        s for _, s in available
        if s and s["game_id"] == paper["game_id"] and s.get("current_round")
        and s["current_round"]["id"] == paper["round_id"]
        and s["current_round"]["state"] == "open" and s["current_round"].get("opened_at")
        and pd.Timestamp(s["current_round"]["submission_deadline"]) == deadline
        and pd.Timestamp(s["current_round"]["opened_at"]) <= pd.Timestamp(s["server_time"]) < deadline
    ]
    if candidate:
        status = min(candidate, key=lambda s: pd.Timestamp(s["server_time"]))
        return pd.Timestamp(status["current_round"]["opened_at"]), status
    return deadline - pd.Timedelta(seconds=30), None


def rally(available, paper, opened, kind):
    """Return the latest complete consecutive cutoff pair admissible for this timing policy."""
    gate = pd.Timestamp(paper["gate"])
    limit = gate - pd.Timedelta(days=1)
    seen = {}
    deadline = pd.Timestamp(paper["logged_deadline"])
    for board in available:
        if board["game_id"] != paper["game_id"] or board.get("frozen_at"):
            continue
        when = pd.Timestamp(board["server_time"])
        cutoff = pd.Timestamp(board["as_of_simulated_at"])
        if cutoff > gate:
            continue
        if kind != "unverified_d1":
            if when >= deadline:
                continue
            if kind == "lag_two" and cutoff > limit:
                continue
            if kind == "rally" and cutoff > limit and when > opened:
                continue
        if cutoff not in seen or when < pd.Timestamp(seen[cutoff]["server_time"]):
            seen[cutoff] = board
    for finish in sorted(seen, reverse=True):
        previous = finish - pd.Timedelta(days=1)
        if previous not in seen:
            continue
        a, b = seen[previous], seen[finish]
        strict = max(pd.Timestamp(obs["server_time"]) for obs in (a, b)) <= opened
        if kind == "rally" and finish > limit and not strict:
            continue
        prior, final = [
            {x["team_id"]: x["released_pnl_eur"] for x in s["entries"] if x["team_name"] != TEAM}
            for s in (a, b)
        ]
        if len(final) != 20 or prior.keys() != final.keys():
            continue
        returns = np.array([v - prior[k] for k, v in final.items()])
        winners, median = int((returns > 0).sum()), float(np.median(returns))
        return {"active": winners >= 14 and median > 5000, "winners": winners, "median": median,
                "end": str(finish), "observed": str(b["server_time"]),
                "strict_preopen": strict,
                "latest_pair": [a, b]}
    return None


def slate(day, args, available, raw=None):
    """Recover exact native orders and the gate-only board and direct-spread decisions."""
    path = args.papers / f"ladders-{day}.json"
    paper = load(path)
    rid, raw_payload, raw_order_receipt, official = ledger_round(args.ledger, paper["game_id"], day)
    if rid != paper["round_id"] or hashlib.sha256(raw_payload.encode()).hexdigest() != paper["incumbent_acceptance"]["book_sha256"]:
        raise ValueError("Paper and accepted book differ")
    accepted, ack = json.loads(raw_payload), json.loads(raw_order_receipt)
    hours = pd.DatetimeIndex(pd.to_datetime(paper["delivery"], utc=True))
    caps = paper["order_constraints"]
    if caps["max_buy_mw_per_product"] != 60 or caps["max_sell_mw_per_product"] != 60:
        raise ValueError("Expected actual 60 MW architecture")
    _, _, native = native_reference(args.ledger, accepted["orders"], ack, hours, caps,
                                    pd.Timestamp(paper["logged_deadline"]))
    opening, status = gates(paper, available)
    snapshots = [b for b, _ in available]
    if raw:
        if (
            raw["round_id"] != rid or raw["native_sha256"] != digest(path)
            or pd.Timestamp(raw["capture_time"]) >= pd.Timestamp(paper["logged_deadline"])
        ):
            raise ValueError("Invalid prospective gate input seal")
        snapshots = [*raw["snapshots"].values(), *snapshots]
    decision = {kind: rally(snapshots, paper, opening, kind) for kind in ("rally", "lag_two", "unverified_d1")}
    center_path = args.centers / f"centers-{day}.parquet"
    center = load(center_path.with_suffix(".json"))
    if (center["round_id"] != rid or digest(center_path) != center["price_sha256"]
            or pd.Timestamp(center["server_after_book"]) >= pd.Timestamp(paper["logged_deadline"])):
        raise ValueError("Unverified direct spread")
    direct = pd.read_parquet(center_path).sp4
    if not hours.equals(direct.index) or not np.isfinite(direct).all():
        raise ValueError("Invalid direct spread products")
    decision["direct1"] = float(direct.mean())
    book = {
        "day": day, "game_id": paper["game_id"], "round_id": rid, "gate": paper["gate"],
        "deadline": paper["logged_deadline"], "actual_open_or_lower_bound": str(opening),
        "status": status, "decision": decision, "native": native.tolist(),
        "native_sha256": digest(path), "direct_sha256": digest(center_path),
    }
    return book, accepted, ack, official


def chosen(book):
    """Apply the preregistered direction and deliberately unverified timing diagnostic."""
    signals = book["decision"]
    b = signals["rally"]
    z = signals["lag_two"]
    late = signals["unverified_d1"]
    return {
        "native": False,
        "rally": b is not None and b["active"],
        "inverse": b is not None and not b["active"],
        "direct1": signals["direct1"] > 1,
        "lag_two": z is not None and z["active"],
        "unverified_d1": late is not None and late["active"],
    }


def grade(book, accepted, ack, raw, curves):
    """Strip actual accepted rows, verify official fills, and reclear native prices and changed sells."""
    result = json.loads(raw) if raw else None
    if not result or not result["score"]["pnl_complete"]:
        raise FileNotFoundError("Official round has not settled")
    if result.get("voided_by") or result["round_id"] != book["round_id"] or result["revision"] != ack["revision"]:
        raise ValueError("Official result does not match accepted book")
    actual, fills = order_frame(accepted["orders"]), order_frame(result["orders"])
    if len(fills) != 480 or keys(actual) != keys(fills):
        raise ValueError("Official result does not match all 480 accepted rows")
    d = book["day"]
    curve = pd.read_parquet(next(curves.glob(f"curves-{d}-*.parquet")))
    native = np.asarray(book["native"])
    actions = chosen(book)
    rows = []
    for i, (h, given) in enumerate(fills.groupby("delivery_utc")):
        z = normalize_prices(*curve.loc[curve.delivery_utc.eq(h), CURVES].to_numpy().T)
        settlement, official_price = given[["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]].iloc[0]
        official_fills = tuple(given.groupby("side").filled_mw.sum().reindex(["buy", "sell"]))
        residual, _ = validate_reinsertion(z, arrays(given), official_price, official_fills)
        observed_spread = settlement - official_price
        if abs(given.pnl_eur.sum() - (official_fills[0] - official_fills[1]) * observed_spread) > .01:
            raise ValueError(f"Official cash does not reconcile at {h}")
        bid, ask, mw = native[:, i]
        for policy, reduced in actions.items():
            price, (b0, b1), (s0, s1) = fill_bounds(residual, (bid, ask, mw, mw * (0.5 if reduced else 1)))
            span = settlement - price
            bounds = sorted(((b0-s1)*span, (b1-s0)*span))
            rows.append((d, h, policy, reduced, (b0-s0)*span, b0, s0, span, observed_spread, *bounds))
    return rows


def summary(frame, windows):
    """Report paired P&L, exposure stress and days where each fixed gate reduced sells."""
    for name, days in windows:
        f = frame[frame.day.isin(days)].copy()
        if f.empty:
            continue
        native = f[f.policy.eq("native")].set_index("time")
        print(name, len(f.day.unique()), flush=True)
        for policy, group in f.groupby("policy"):
            g = group.set_index("time").copy()
            g["edge"] = g.cash - native.cash
            g["stress"] = g.edge - 5 * ((g.buy - g.sell) - (native.buy - native.sell)).abs()
            by_day = g.groupby("day")[["edge", "stress", "cash"]].sum()
            print(policy, "active_days", g[g.reduced].day.nunique(),
                  "edge", round(by_day.edge.sum(),2), "drop2", round(by_day.edge.sum()-by_day.edge.nlargest(2).sum(),2),
                  "stress5", round(by_day.stress.sum(),2), "worst", round(by_day.cash.min(),2),
                  "wins", int(by_day.edge.gt(.01).sum()), flush=True)


def run(args):
    """Watch unclosed gates or grade the fixed historical and forward samples."""
    registration = load(args.output / "registration.json")
    cohort = registration["delivery_days"]
    if args.watch:
        stop = time.monotonic() + args.watch
        while time.monotonic() < stop:
            available = archive(args.board)
            for day in cohort:
                paper = args.papers / f"ladders-{day}.json"
                dest = args.output / f"book-{day}.json"
                if dest.exists() or not paper.exists():
                    continue
                deadline = pd.Timestamp(load(paper)["logged_deadline"])
                now = pd.Timestamp.now(tz="UTC")
                if now >= deadline - pd.Timedelta(seconds=1):
                    continue
                try:
                    book, *_ = slate(day, args, available)
                    now = pd.Timestamp.now(tz="UTC")
                    if now < deadline - pd.Timedelta(seconds=1):
                        book["capture_time"] = str(now)
                        tmp = dest.with_suffix(".tmp")
                        tmp.write_text(json.dumps(book, sort_keys=True))
                        tmp.rename(dest)
                        signal = book["decision"]["rally"]
                        print("Frozen", day, now, "paired", bool(book["status"]),
                              "rally", None if signal is None else signal["active"], flush=True)
                except (OSError, ValueError, KeyError, TypeError) as error:
                    print("Recoverable", day, type(error).__name__, str(error), flush=True)
            if (args.output / f"book-{cohort[-1]}.json").exists():
                break
            time.sleep(.75)
        return
    available = archive(args.board)
    history = pd.date_range(START, pd.Timestamp(cohort[0]) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    rows, decisions = [], []
    for day in list(history) + cohort:
        locked = args.output / f"book-{day}.json"
        raw_path = args.output / f"gate-{day}.json"
        raw = load(raw_path) if raw_path.exists() else None
        try:
            book, accepted, ack, result = slate(day, args, available, raw)
            source = "historical"
            if day in cohort:
                if locked.exists():
                    book = load(locked)
                    source = "book_frozen"
                elif raw:
                    earlier = [(b, s) for b, s in available
                               if s and pd.Timestamp(s["server_time"]) <= pd.Timestamp(raw["capture_time"])]
                    book, accepted, ack, result = slate(day,args,earlier,raw)
                    source = "inputs_frozen"
                else:
                    print("No paper", day, flush=True)
                    continue
            rows.extend(grade(book, accepted, ack, result, args.curves))
            decisions.append({"day":day,"source":source,**{
                f"{k}_{i}": v[i] if v else None for k,v in book["decision"].items() if k!="direct1"
                for i in ("end","active","strict_preopen")
            }, "direct":book["decision"]["direct1"]})
        except (OSError, StopIteration, KeyError, ValueError, TypeError) as error:
            print("Unavailable", day, type(error).__name__, str(error), flush=True)
    frame = pd.DataFrame(rows, columns=[
        "day", "time", "policy", "reduced", "cash", "buy", "sell", "spread", "observed_spread", "low", "high"
    ])
    frame.to_parquet(args.output / "grades.parquet", index=False)
    pd.DataFrame(decisions).to_csv(args.output / "decisions.csv", index=False)
    summary(frame, (("historical_early",[d for d in history if d < SPLIT]),
                    ("historical_late",[d for d in history if d >= SPLIT]),
                    ("registered_forward",cohort),
                    ("book_frozen_subset",[d["day"] for d in decisions if d["source"]=="book_frozen"])))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger", type=Path, default=LEDGER)
    for name in ("board","centers","curves","papers","output"):
        p.add_argument(f"--{name}", type=Path, required=True)
    p.add_argument("--watch", type=int, default=0)
    run(p.parse_args())
