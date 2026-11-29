"""Replay a modest native-quote tilt following a public full-cap score signature."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def signatures(boards, spreads):
    """Detect two prior top-three rivals matching a constant 60 MW position to two cents."""
    snapshots = {}
    for path in boards.glob("????-??-??.json"):
        board = json.loads(path.read_bytes())
        if board["total_teams"] == len(board["entries"]) and not board["frozen_at"]:
            snapshots[pd.Timestamp(board["as_of_simulated_at"])] = board
    for cutoff, current in sorted(snapshots.items()):
        prior = snapshots.get(cutoff - pd.Timedelta(days=1))
        if not prior or (current["game_id"], current["history_revision"]) != (
            prior["game_id"],
            prior["history_revision"],
        ):
            continue
        rates = spreads.reindex(
            pd.date_range(end=cutoff - pd.Timedelta(hours=1), periods=24, freq="h")
        )
        if rates.isna().any():
            continue
        total = 60 * rates.sum()
        if abs(total) <= 0.02:
            continue
        leaders = sorted(
            (e for e in prior["entries"] if e["team_name"] != "2Good2BeTrue"),
            key=lambda e: e["rank"],
        )[:3]
        final = {e["team_name"]: e["released_pnl_eur"] for e in current["entries"]}
        for sign in (1, -1):
            matches = [
                e["team_name"]
                for e in leaders
                if abs(final[e["team_name"]] - e["released_pnl_eur"] - sign * total)
                <= 0.02
            ]
            if len(matches) >= 2:
                yield cutoff, sign, matches, current, prior


def tilt(book, sign):
    """Move the outermost 6 MW limit on the selected side to one tick inside the opposite side."""
    bids, asks, buy, sell = (a.copy() for a in book)
    if (
        len(bids) != 10
        or len(asks) != 10
        or not np.all(buy == 6)
        or not np.all(sell == 6)
    ):
        raise ValueError("Expected a full native 60 MW book")
    if sign > 0:
        bids[bids.argmin()] = round(asks.min() - 0.0001, 4)
    else:
        asks[asks.argmax()] = round(bids.max() + 0.0001, 4)
    if bids.max() >= asks.min():
        raise ValueError("Crossed alternative")
    return bids, asks, buy, sell


def grade(args, auction):
    """Verify gate timing, reproduce live fills and re-clear the tilted book and its mirror."""
    records = []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        tape = pd.read_sql(
            "select delivery_utc, settlement-day_ahead as spread from live_market where realised_available and voided_by is null",
            conn,
        )
        spreads = tape.set_index(pd.to_datetime(tape.delivery_utc, utc=True)).spread
        for cut, sign, teams, board, prior in signatures(args.boards, spreads):
            day = (cut + pd.Timedelta(hours=12)).date()
            file = args.gates / f"{day}.json"
            if not file.exists():
                print("Missing gate", day)
                continue
            gate = json.loads(file.read_bytes())
            if (
                gate["game_id"] != board["game_id"]
                or pd.Timestamp(gate["gate"]) != cut
                or max(pd.Timestamp(s["server_time"]) for s in (prior, board))
                >= pd.Timestamp(gate["deadline"])
            ):
                print("Unavailable board at gate", day)
                continue
            result = conn.execute(
                "select data from results where round_id=? and complete=1",
                (gate["round_id"],),
            ).fetchone()
            if not result:
                continue
            result = json.loads(result[0])
            if result.get("voided_by") or not result["score"]["pnl_complete"]:
                continue
            actual = auction.order_frame(result["orders"])
            native = actual
            trial = conn.execute(
                "select trial_id from trial_rounds where round_id=?",
                (gate["round_id"],),
            ).fetchone()
            if trial:
                proof = json.loads(
                    (
                        args.ledger.parent
                        / "trials"
                        / trial[0]
                        / (gate["round_id"] + ".json")
                    ).read_bytes()
                )
                native = auction.order_frame(proof["full_v3"])
            name = f"curves-{day}-{(pd.Timestamp(day) + pd.Timedelta(days=1)).date()}.parquet"
            src = next((d / name for d in args.curves if (d / name).exists()), None)
            if src is None:
                print("Missing curves", day)
                continue
            market = pd.read_parquet(src).groupby("delivery_utc")
            for hour, own in actual.groupby("delivery_utc"):
                base = auction.arrays(native[native.delivery_utc == hour])
                grid = auction.normalize_prices(
                    *market.get_group(hour)[auction.CURVES].to_numpy().T
                )
                buys, sells = (
                    own.groupby("side")
                    .filled_mw.sum()
                    .reindex(["buy", "sell"], fill_value=0)
                )
                stripped, _ = auction.validate_reinsertion(
                    grid,
                    auction.arrays(own),
                    own.day_ahead_price_eur_mwh.iloc[0],
                    (buys, sells),
                )
                values = []
                for proposed in (base, tilt(base, sign), tilt(base, -sign)):
                    clear, (bl, bh), (sl, sh) = auction.fill_bounds(stripped, proposed)
                    if bh - bl + sh - sl > 0.00201:
                        raise ValueError("Ambiguous fill bounds")
                    q = bl - sl
                    cash = q * (own.realised_price_eur_mwh.iloc[0] - clear)
                    values.append((cash, cash - 0.01843 * q * (q - buys + sells), q))
                raw, adj, net = values[0]
                for label, (gross, modeled, qty) in zip(
                    ("follow", "reverse"), values[1:], strict=True
                ):
                    records.append(
                        dict(
                            day=str(day),
                            hour=hour,
                            side=sign,
                            names=", ".join(teams),
                            rule=label,
                            native=raw,
                            edge=gross - raw,
                            feedback=modeled - adj,
                            changed_mwh=abs(qty - net),
                        )
                    )
    return pd.DataFrame(records)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("engine", "boards", "gates", "ledger", "output"):
        p.add_argument(arg, type=Path)
    p.add_argument("curves", nargs="+", type=Path)
    a = p.parse_args()
    sys.path.insert(0, str(a.engine))
    import score_wider_phase as auction

    out = grade(a, auction)
    if len(out):
        daily = out.groupby(["day", "rule", "side", "names"], as_index=False).sum(
            numeric_only=True
        )
        daily["stress5"] = daily.feedback - 5 * daily.changed_mwh
        daily.to_csv(a.output, index=False, float_format="%.4f")
        print(
            daily.groupby("rule")[["edge", "feedback", "changed_mwh", "stress5"]]
            .sum()
            .round(2)
            .to_string()
        )
