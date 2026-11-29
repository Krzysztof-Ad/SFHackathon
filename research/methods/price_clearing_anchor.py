"""Price a native V3 book that avoids offering below the gate's physical clearing estimate."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def anchors(group, da, spread, cap):
    """Return a native, sell-floor and two-sided book, preserving the original rung volumes."""
    bids = group.buy.to_numpy()
    asks = group.sell.to_numpy()
    shift = max(0.0, da + 4.5 - min(asks)) if spread >= -5 else 0.0
    shift = round(min(shift, cap - max(asks)), 4)
    raised = np.round(asks + shift, 4)
    return {
        "native": (bids, asks),
        "sell_floor": (bids, raised),
        "both": (np.round(bids + shift, 4), raised),
    }


def grade(gates, data, days):
    """Verify official reinsertion and re-clear each dated order grid at published settlement."""
    from candidate import db
    from evening_deferral import levels
    from v5_score import strip, clear_many

    rows = []
    with db() as conn:
        for day in days:
            date = str(day.date())
            r = json.loads((gates / f"{date}.json").read_bytes())
            src = gates / f"forecast-{date}.parquet"
            if hashlib.sha256(src.read_bytes()).hexdigest() != r["forecast_sha256"]:
                raise ValueError("Changed original physical forecast")
            source = levels(date, r)
            if source is None:
                raise ValueError(f"Missing predeadline sources on {date}")
            quotes, _ = source
            forecast = pd.read_parquet(src, columns=["da", "physical_spread"])
            if not np.isfinite(forecast.to_numpy()).all() or pd.Timestamp(
                r["server_after_book"]
            ) >= pd.Timestamp(r["deadline"]):
                raise ValueError("Invalid gate-time forecast")
            (raw,) = conn.execute(
                "SELECT data FROM results WHERE complete=1 AND round_id=?",
                (r["round_id"],),
            ).fetchone()
            result = json.loads(raw)
            if result.get("voided_by") or not result["score"]["pnl_complete"]:
                raise ValueError(f"Invalid cash on {date}")
            actual = pd.DataFrame(result["orders"])
            actual.index = pd.to_datetime(actual.delivery_utc, utc=True)
            curves = pd.read_parquet(
                data / f"curves-{date}-{(day + pd.Timedelta(days=1)).date()}.parquet"
            ).groupby("delivery_utc")
            for hour, group in quotes.groupby(level=0):
                own = actual.loc[[hour]]
                market = strip(curves.get_group(hour), own)
                f = forecast.loc[hour]
                books = anchors(
                    group,
                    f.da,
                    f.physical_spread,
                    r["order_constraints"]["price_cap_eur_mwh"],
                )
                sizes = group.mw.to_numpy()
                for name, (bids, asks) in books.items():
                    price, bought, sold = clear_many(*market, bids, sizes, asks, sizes)
                    net = bought - sold
                    cash = net * (own.realised_price_eur_mwh.iloc[0] - price)
                    rows.append((hour, name, net, cash))
    return pd.DataFrame(rows, columns=["hour", "policy", "net", "cash"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "engine",
        type=Path,
        help="Directory containing the thermal_gate research methods",
    )
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine))
    grade(
        args.data / "v5/forward",
        args.data,
        pd.date_range(args.start, args.end, tz="UTC"),
    ).to_parquet(args.output, index=False)
