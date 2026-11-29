"""Grade nonlinear and fixed native V3 overlays, including queue bounds and signed feedback."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "underfilled-agreement"))
from agreement import DAY, native_for, sha

METHODS = ["native", "weights", "inner", "fixed10", "fixed20", "outer", "center"]
W = np.array([10.0, 7.333, 4.667, 2.0])
BETA = 0.01843


def orders(bids, asks, signal, floor, cap):
    """Return ten valid rungs per side for each registered policy and the signed nonlinear shift."""
    size = np.full(10, 6.0)
    native = (bids, asks, size, size)
    books = {name: native for name in METHODS}
    if abs(signal) <= 15:
        return books, 0.0
    sign = np.sign(signal)
    distance = min(20.0, 10 * ((abs(signal) - 15) / 10) ** 1.35)
    lower = int(round(floor * 10000))
    upper = int(round(cap * 10000))
    bt = np.rint(bids * 10000).astype(int)
    at = np.rint(asks * 10000).astype(int)
    for name, delta in [
        ("weights", 0),
        ("inner", distance),
        ("fixed10", 10),
        ("fixed20", 20),
        ("outer", distance),
        ("center", distance),
    ]:
        b, s = bt.copy(), at.copy()
        bv, sv = size.copy(), size.copy()
        move = int(np.rint(delta * 10000))
        idx = slice(6, 10) if name == "outer" else slice(0, 4)
        if name == "center":
            b = np.clip(bt + sign * move, lower, upper)
            s = np.clip(at + sign * move, lower, upper)
            if b.max() >= s.min():
                if sign > 0:
                    b = np.minimum(b, s.min() - 1)
                else:
                    s = np.maximum(s, b.max() + 1)
        elif sign > 0:
            b[idx] = np.minimum(bt[:4] + move, at.min() - 1)
            bv[idx] = W
        else:
            s[idx] = np.maximum(at[:4] - move, bt.max() + 1)
            sv[idx] = W
        if (
            b.max() >= s.min()
            or min(b.min(), s.min()) < lower
            or max(b.max(), s.max()) > upper
            or not np.isclose(bv.sum(), 60)
            or not np.isclose(sv.sum(), 60)
        ):
            raise ValueError(f"Illegal {name} order grid")
        books[name] = (b / 10000, s / 10000, bv, sv)
    return books, sign * distance


def grade_day(args, day, pred, db, engine):
    """Reconcile observed trading first and grade counterfactual positions using independently cleared prices."""
    date = day.date()
    receipt = json.loads((args.receipts / f"{date}.json").read_bytes())
    if pd.Timestamp(receipt["gate"]) != day - DAY / 2 or pd.Timestamp(
        receipt["server_after_book"]
    ) >= pd.Timestamp(receipt["deadline"]):
        raise ValueError("Invalid round receipt")
    caps = receipt["order_constraints"]
    if (
        any(
            caps[k] != 60 for k in ("max_buy_mw_per_product", "max_sell_mw_per_product")
        )
        or caps["max_orders_per_side_per_product"] != 10
    ):
        raise ValueError("Wrong phase")
    native, nhash = native_for(args, db, receipt)
    row = db.execute(
        "SELECT data FROM results WHERE round_id=? AND complete=1",
        (receipt["round_id"],),
    ).fetchone()
    if row is None:
        raise ValueError("No complete results")
    result = json.loads(row[0])
    if (
        result["round_id"] != receipt["round_id"]
        or result["game_id"] != receipt["game_id"]
        or result.get("voided_by")
        or not result["score"]["pnl_complete"]
    ):
        raise ValueError("Invalid outcome")
    curve = args.curves / f"curves-{date}-{(day + DAY).date()}.parquet"
    markets = pd.read_parquet(curve).groupby("delivery_utc")
    official = engine.order_frame(result["orders"]).groupby("delivery_utc")
    rows = []
    for i, t in enumerate(pd.date_range(day, periods=24, freq="h")):
        signal = pred.loc[t, "sp_stale"]
        forecast_da = pred.loc[t, "da_stale"]
        own = official.get_group(t)
        buy, sell = (
            own.groupby("side").filled_mw.sum().reindex(["buy", "sell"], fill_value=0)
        )
        observed = own.iloc[0].day_ahead_price_eur_mwh
        settle = own.iloc[0].realised_price_eur_mwh
        grid = engine.normalize_prices(
            *markets.get_group(t)[engine.CURVES].to_numpy().T
        )
        stripped, _ = engine.validate_reinsertion(
            grid, engine.arrays(own), observed, (buy, sell)
        )
        bp, sp = native["buy"][i], native["sell"][i]
        books, shift = orders(
            bp, sp, signal, caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
        )
        obs = dict(
            hour=t,
            signal=signal,
            da_forecast=forecast_da,
            native_center=(bp.max() + sp.min()) / 2,
            shift=shift,
            actual=own.pnl_eur.sum(),
            actual_net=buy - sell,
            settle=settle,
            observed_clear=observed,
        )
        for policy, book in books.items():
            if policy != "native" and not shift:
                for col in ["", "_net", "_clear", "_feedback", "_queue"]:
                    obs[policy + col] = obs["native" + col]
                continue
            price, (b0, b1), (s0, s1) = engine.fill_bounds(stripped, book)
            net = b0 - s0
            obs[policy] = net * (settle - price)
            obs[policy + "_net"] = net
            obs[policy + "_clear"] = price
            obs[policy + "_feedback"] = net * (
                settle - BETA * (net - obs["actual_net"]) - price
            )
            obs[policy + "_queue"] = abs((b1 - s0 - b0 + s1) * (settle - price))
        rows.append(obs)
    return rows, dict(
        day=str(date),
        round=receipt["round_id"],
        native_sha256=nhash,
        curve_sha256=sha(curve.read_bytes()),
        result_sha256=sha(row[0].encode()),
    )


def score(args):
    """Write complete matched hourly scores, the input forecast identity and all explicit archive gaps."""
    sys.path.insert(0, str(args.engine))
    import score_wider_phase as engine

    pred = pd.read_parquet(args.signal)[["da_stale", "sp_stale"]].sort_index()
    if not pred.index.is_unique or not np.isfinite(pred).all().all():
        raise ValueError("Invalid signal archive")
    dates = pd.date_range(pred.index[0].normalize(), pred.index[-1].normalize())
    rows = []
    sources = []
    gaps = []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for day in dates:
            try:
                r, s = grade_day(args, day, pred, db, engine)
            except (ValueError, KeyError, FileNotFoundError) as exc:
                gaps.append(dict(date=str(day.date()), reason=str(exc)))
                continue
            rows.extend(r)
            sources.append(s)
    pd.DataFrame(rows).to_parquet(args.output, index=False)
    pd.DataFrame(sources).to_csv(args.output.with_suffix(".sources.csv"), index=False)
    args.output.with_suffix(".gaps.json").write_text(
        json.dumps(
            dict(signal_sha256=sha(args.signal.read_bytes()), gaps=gaps), indent=2
        )
        + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("signal", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--curves", type=Path, default=Path("/private/tmp/sfh-thermal-gate"))
    p.add_argument(
        "--receipts",
        type=Path,
        default=Path("/private/tmp/sfh-thermal-gate/v5/forward"),
    )
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    p.add_argument(
        "--engine",
        type=Path,
        default=Path("/private/tmp/sfh-public-rally/research/methods"),
    )
    score(p.parse_args())
