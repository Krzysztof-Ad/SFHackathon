"""Value registered center changes on hourly products with a verified V3 component forecast."""

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def offsets(spread):
    """Return EUR/MWh shifts for the registered acceleration and fixed-distance controls."""
    sign = np.sign(spread) if abs(spread) > 15 else 0
    return dict(
        native=0,
        nonlinear=sign * min(20, 10 * (max(abs(spread) - 15, 0) / 10) ** 1.35),
        fixed10=sign * 10,
        fixed20=sign * 20,
    )


def grade(args, auction):
    """Remove and reinsert each actual native book before pricing alternative limits and fills."""
    rows = []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for d in pd.date_range("2026-04-26", "2026-05-01", tz="UTC"):
            day = str(d.date())
            path = args.receipts / f"{day}.json"
            if not path.exists():
                continue
            z = json.loads(path.read_bytes())
            if not z["matched"] or pd.Timestamp(z["captured"]) >= pd.Timestamp(
                z["deadline"]
            ):
                continue
            rt = db.execute(
                "select r.payload, s.data from rounds r join results s using (round_id) where s.complete=1 and r.round_id=?",
                (z["round_id"],),
            ).fetchone()
            market = (
                args.curves
                / f"curves-{day}-{(d + pd.Timedelta(days=1)).date()}.parquet"
            )
            if rt is None or not market.exists():
                continue
            if hashlib.sha256(rt[0].encode()).hexdigest() != z["source_sha256"]:
                raise ValueError("Different native source")
            result = json.loads(rt[1])
            gate = json.loads((args.gates / path.name).read_bytes())
            if (
                result.get("voided_by")
                or not result["score"]["pnl_complete"]
                or gate["round_id"] != z["round_id"]
            ):
                raise ValueError("Invalid release")
            caps = gate["order_constraints"]
            lo, hi = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
            actual = auction.order_frame(result["orders"]).groupby("delivery_utc")
            curves = pd.read_parquet(market).groupby("delivery_utc")
            for hour, own in actual:
                b, s = (
                    own.groupby("side")
                    .filled_mw.sum()
                    .reindex(["buy", "sell"], fill_value=0)
                )
                clear = own.day_ahead_price_eur_mwh.iloc[0]
                mark = own.realised_price_eur_mwh.iloc[0]
                ba, sa, bv, sv = auction.arrays(own)
                grid = auction.normalize_prices(
                    *curves.get_group(hour)[auction.CURVES].to_numpy().T
                )
                residual, _ = auction.validate_reinsertion(
                    grid, (ba, sa, bv, sv), clear, (b, s)
                )
                sp = z["spread"][hour.hour]
                for label, shift in offsets(sp).items():
                    a = np.round(ba + shift, 4)
                    q = np.round(sa + shift, 4)
                    book = (
                        np.minimum(a[a >= lo], hi),
                        np.maximum(q[q <= hi], lo),
                        bv[a >= lo],
                        sv[q <= hi],
                    )
                    price, (bl, bh), (sl, sh) = auction.fill_bounds(residual, book)
                    if bh - bl + sh - sl > 0.00201:
                        raise ValueError("Material queue uncertainty")
                    net = bl - sl
                    cash = net * (mark - price)
                    rows.append(
                        dict(
                            day=day,
                            hour=hour,
                            mode=label,
                            spread=sp,
                            realised_spread=mark - clear,
                            shift=shift,
                            net=net,
                            native_net=b - s,
                            raw=cash,
                            edge=cash - own.pnl_eur.sum(),
                            feedback=cash
                            - own.pnl_eur.sum()
                            - 0.01843 * net * (net - b + s),
                            changed=abs(net - b + s),
                        )
                    )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("engine", "receipts", "gates", "ledger", "curves", "output"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    sys.path.insert(0, str(a.engine))
    import score_wider_phase as auction

    out = grade(a, auction)
    if not out.empty:
        out.to_csv(a.output, index=False, float_format="%.6f")
        print(
            out.groupby("mode")[["edge", "feedback", "changed"]]
            .sum()
            .round()
            .to_string()
        )
