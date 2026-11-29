"""Re-clear actual native 60 MW morning books with submitted sell volume halved or removed."""

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

from v5_score import clear_many, strip


def marks(ledger, folders, first, last, reprice=False):
    """Score the 24 UTC delivery hours on each complete nontrial native day with cached curves."""
    rows = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (raw,) in db.execute(
            "SELECT data FROM results WHERE complete=1 AND round_id NOT IN "
            "(SELECT round_id FROM trial_rounds) ORDER BY rowid DESC"
        ):
            res = json.loads(raw)
            if not res or res.get("voided_by") or len(res["orders"]) != 480:
                continue
            orders = pd.DataFrame(res["orders"])
            orders["hour"] = pd.to_datetime(orders.delivery_utc, utc=True)
            day = orders.hour.min().date()
            if not first <= str(day) <= last or not orders.volume_mw.eq(6).all():
                continue
            file = f"curves-{day}-{day+pd.Timedelta(days=1)}.parquet"
            path = next((folder/file for folder in folders if (folder/file).exists()), None)
            if path is None:
                raise ValueError(f"Missing released curve on {day}")
            curves = pd.read_parquet(path).groupby("delivery_utc")
            for hour, a in orders.groupby("hour"):
                canonical = 6 <= hour.hour < 12
                local = 6 <= hour.tz_convert("Europe/Prague").hour < 10
                buy = a[a.side.eq("buy")]
                sell = a[a.side.eq("sell")].sort_values("price_eur_mwh", kind="stable")
                actual = buy.filled_mw.sum() - sell.filled_mw.sum()
                settle = a.realised_price_eur_mwh.iloc[0]
                spread = settle - a.day_ahead_price_eur_mwh.iloc[0]
                native = a.pnl_eur.sum()
                if canonical or local:
                    grid = strip(curves.get_group(hour), a)
                for option in ((2, 9) if reprice else (0.5, 0.0)):
                    gain = changed = feedback = 0.0
                    if canonical or local:
                        asks = sell.price_eur_mwh.to_numpy(copy=True)
                        volumes = sell.volume_mw.to_numpy()
                        if reprice:
                            asks[0] = asks[option]
                        else:
                            volumes = option * volumes
                        price, b, s = clear_many(
                            *grid, buy.price_eur_mwh.to_numpy(), buy.volume_mw.to_numpy(),
                            asks, volumes,
                        )
                        net = b-s
                        gain = net*(settle-price)-native
                        changed = abs(net-actual)
                        feedback = -0.0187*net*(net-actual)
                    for window, active in (("UTC_06_12",canonical),("Prague_06_10",local)):
                        rows.append((hour, window, option, native, gain if active else 0,
                                     changed if active else 0, feedback if active else 0, spread,
                                     native if active and actual < 0 and spread > 0 else 0,
                                     native if active and actual < 0 and spread < 0 else 0))
    x = pd.DataFrame(rows, columns=["hour","window","fraction","native","gain","changed","fb","spread",
                                  "native_short_positive","native_short_negative"])
    x["stress"] = x.gain - 5*x.changed
    x["feedback_gain"] = x.gain + x.fb
    x["feedback_stress"] = x.stress + x.fb
    for name, mask in (("negative", x.spread<0), ("positive_to_50",x.spread.between(0,50)),
                       ("above_50", x.spread>50)):
        x[name] = x.gain.where(mask,0)
    return x


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("first")
    p.add_argument("last")
    p.add_argument("output", type=Path)
    p.add_argument("curves", type=Path, nargs="+")
    p.add_argument("--reprice", action="store_true", help="Move the first ask to rung index 2 or 9")
    a = p.parse_args()
    x = marks(a.ledger, a.curves, a.first, a.last, reprice=a.reprice)
    x.to_parquet(a.output, index=False)
