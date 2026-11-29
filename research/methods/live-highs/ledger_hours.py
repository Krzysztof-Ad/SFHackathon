"""Build one row per live delivery hour from the writer ledger: native V3 quotes, fills and released prices.

Usage: python ledger_hours.py OUT.parquet
Reads ~/.local/state/sfhackathon/live/ledger.sqlite3 read-only. `fair` is the midpoint of the best
buy and best sell limit, which equals the accepted V3 center whenever the book is the symmetric native ladder.
"""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd

LEDGER = Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3"


def load_hours() -> pd.DataFrame:
    """Return hourly rows indexed by delivery_utc with quotes, fills, clearing and settlement."""
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    rows = []
    for (rowid, round_id, data) in db.execute(
            "SELECT r.rowid, r.round_id, s.data FROM rounds r JOIN results s USING(round_id) "
            "WHERE s.complete=1 AND s.data IS NOT NULL ORDER BY r.rowid"):
        res = json.loads(data)
        if res.get("voided_by") or not res.get("orders"):
            continue
        df = pd.DataFrame(res["orders"])
        for delivery, g in df.groupby("delivery_utc", sort=True):
            b, s = g[g.side == "buy"], g[g.side == "sell"]
            rows.append(dict(
                delivery_utc=delivery, round_id=round_id, seq=rowid,
                n_buy=len(b), n_sell=len(s),
                buy_mw=b.volume_mw.sum(), sell_mw=s.volume_mw.sum(),
                best_buy=b.price_eur_mwh.max() if len(b) else float("nan"),
                best_sell=s.price_eur_mwh.min() if len(s) else float("nan"),
                worst_buy=b.price_eur_mwh.min() if len(b) else float("nan"),
                worst_sell=s.price_eur_mwh.max() if len(s) else float("nan"),
                fill_buy=b.filled_mw.sum(), fill_sell=s.filled_mw.sum(),
                da=g.day_ahead_price_eur_mwh.iloc[0], settle=g.realised_price_eur_mwh.iloc[0],
                pnl=g.pnl_eur.sum(),
            ))
    out = pd.DataFrame(rows)
    out["delivery_utc"] = pd.to_datetime(out["delivery_utc"], utc=True)
    out = out.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc").sort_index()
    out["fair"] = (out.best_buy + out.best_sell) / 2
    out["half_width"] = (out.best_sell - out.best_buy) / 2
    out["net"] = out.fill_buy - out.fill_sell
    out["spread"] = out.settle - out.da
    return out


if __name__ == "__main__":
    hours = load_hours()
    hours.to_parquet(sys.argv[1])
    print(hours.shape, hours.index.min(), hours.index.max())
