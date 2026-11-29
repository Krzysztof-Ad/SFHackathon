"""Compare Prague 06–09 local fair-limited 6 MW bids against unchanged native auctions."""

import argparse
import json
import sqlite3
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "underfilled-agreement"))
from agreement import DAY, native_for, sha
from report import standings, LEADERS, TEAM


def score_day(args, db, engine, day):
    """Re-clear native and both morning bids using gate-time book, V5 forecast and released curves."""
    date = day.date()
    receipt = json.loads((args.forward / f"{date}.json").read_bytes())
    native, nhash = native_for(args, db, receipt)
    raw = (args.forward / f"forecast-{date}.parquet").read_bytes()
    forecast = pd.read_parquet(BytesIO(raw))[["da", "physical_spread"]]
    hours = pd.date_range(day, periods=24, freq="h")
    if (
        not forecast.index.equals(hours)
        or not np.isfinite(forecast).all().all()
        or sha(raw) != receipt["forecast_sha256"]
        or pd.Timestamp(receipt["gate"]) != day - DAY / 2
        or pd.Timestamp(receipt["model"]["end_exclusive"]) >= day - DAY / 2
        or pd.Timestamp(receipt["server_after_book"])
        >= pd.Timestamp(receipt["deadline"])
    ):
        raise ValueError("Invalid gate-stamped forecast")
    row = db.execute(
        "SELECT data FROM results WHERE round_id=? AND complete=1",
        (receipt["round_id"],),
    ).fetchone()
    if not row:
        raise ValueError("Missing settled outcome")
    result = json.loads(row[0])
    if (
        result["game_id"] != receipt["game_id"]
        or result["round_id"] != receipt["round_id"]
        or result.get("voided_by")
        or not result["score"]["pnl_complete"]
    ):
        raise ValueError("Invalid official result")
    curve = args.curves / f"curves-{date}-{(day + DAY).date()}.parquet"
    markets = pd.read_parquet(curve).groupby("delivery_utc")
    actual = engine.order_frame(result["orders"]).groupby("delivery_utc")
    rows = []
    cap = int(np.rint(receipt["order_constraints"]["price_cap_eur_mwh"] * 10000))
    size = np.full(10, 6.0)
    for i, t in enumerate(hours):
        own = actual.get_group(t)
        settle = own.iloc[0].realised_price_eur_mwh
        buys, sells = (
            own.groupby("side").filled_mw.sum().reindex(["buy", "sell"], fill_value=0)
        )
        grid = engine.normalize_prices(
            *markets.get_group(t)[engine.CURVES].to_numpy().T
        )
        stripped, _ = engine.validate_reinsertion(
            grid, engine.arrays(own), own.iloc[0].day_ahead_price_eur_mwh, (buys, sells)
        )
        bid = native["buy"][i]
        ask = native["sell"][i]
        local = t.tz_convert("Europe/Prague")
        morning = 6 <= local.hour < 10
        da, spread = forecast.loc[t]
        new = bid[-1]
        if morning:
            new = (
                max(
                    int(np.rint(new * 10000)),
                    min(
                        cap,
                        int(np.rint(ask[0] * 10000)) - 1,
                        int(np.rint((da + spread - 5) * 10000)),
                    ),
                )
                / 10000
            )
        if new >= ask[0]:
            raise ValueError("Crossed native/modified book")
        conditional = new if spread > 5 else bid[-1]
        obs = dict(
            hour=t,
            local_hour=local.hour,
            da_forecast=da,
            spread_forecast=spread,
            settle=settle,
            actual=own.pnl_eur.sum(),
            conditional_move=conditional != bid[-1],
            always_move=new != bid[-1],
        )
        marks = {}
        for policy, price in [
            ("v3", bid[-1]),
            ("conditional", conditional),
            ("unconditional", new),
        ]:
            if price not in marks:
                prices = bid.copy()
                prices[-1] = price
                clear, (b0, b1), (s0, s1) = engine.fill_bounds(
                    stripped, (prices, ask, size, size)
                )
                marks[price] = (
                    clear,
                    (b0 - s0) * (settle - clear),
                    b0 - s0,
                    abs((b1 - s0 - b0 + s1) * (settle - clear)),
                )
            clear, cash, net, width = marks[price]
            obs.update(
                {
                    policy: cash,
                    policy + "_net": net,
                    policy + "_clear": clear,
                    policy + "_queue_eur": width,
                }
            )
        rows.append(obs)
    source = dict(
        date=date,
        round=receipt["round_id"],
        native_sha256=nhash,
        forecast_sha256=sha(raw),
        curve_sha256=sha(curve.read_bytes()),
        result_sha256=sha(row[0].encode()),
    )
    return rows, source


def main(args):
    """Write every eligible hourly result and a ledger of missing days and source fingerprints."""
    sys.path.insert(0, str(args.engine))
    import score_wider_phase as engine

    allrows = []
    sources = []
    gaps = []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for day in pd.date_range(args.first, args.last, tz="UTC"):
            try:
                rows, source = score_day(args, db, engine, day)
            except (KeyError, ValueError, FileNotFoundError) as exc:
                gaps.append(dict(date=str(day.date()), reason=str(exc)))
                continue
            allrows.extend(rows)
            sources.append(source)
    data = pd.DataFrame(allrows).set_index("hour")
    data.to_csv(args.output, float_format="%.8f")
    pd.DataFrame(sources).to_csv(args.output.with_suffix(".sources.csv"), index=False)
    args.output.with_suffix(".gaps.json").write_text(json.dumps(gaps, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("last")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--forward", type=Path, default=Path("/private/tmp/sfh-thermal-gate/v5/forward")
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    parser.add_argument(
        "--curves", type=Path, default=Path("/private/tmp/sfh-thermal-gate")
    )
    parser.add_argument(
        "--engine",
        type=Path,
        default=Path("/private/tmp/sfh-public-rally/research/methods"),
    )
    main(parser.parse_args())
