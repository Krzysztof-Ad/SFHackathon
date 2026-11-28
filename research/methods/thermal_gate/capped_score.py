"""Grade the exact preregistered translated and native order rows on released 60 MW curves."""

import hashlib
import json
from pathlib import Path

import pandas as pd

from candidate import db
from frozen import DATA
from v5_score import clear_many, strip

OUT = Path.home() / ".local/state/sfhackathon/research/v5-capped-native"


def grade():
    """Replay both audit books against the same residual curves and retain each hourly fill and cash result."""
    records = []
    gaps = []
    with db() as conn:
        for file in sorted(OUT.glob("20??-??-??.json")):
            receipt = json.loads(file.read_text())
            if receipt["status"] == "gap":
                gaps.append(receipt["day"])
                continue
            day = pd.Timestamp(receipt["day"], tz="UTC")
            next_day = day + pd.Timedelta(days=1)
            curves = DATA / f"curves-{day.date()}-{next_day.date()}.parquet"
            result = conn.execute(
                "select data from results where round_id=? and complete=1",
                (receipt["round_id"],),
            ).fetchone()
            if not result or not curves.exists():
                continue
            official = json.loads(result[0])
            if official.get("voided_by"):
                continue
            path = OUT / f"orders-{day.date()}.json"
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != receipt[
                "book_sha256"
            ] or pd.Timestamp(receipt["server_after_book"]) >= pd.Timestamp(
                receipt["deadline"]
            ):
                raise ValueError("Invalid preregistered book or timestamp")
            actual = pd.DataFrame(official["orders"])
            actual.index = pd.to_datetime(actual.delivery_utc, utc=True)
            market = pd.read_parquet(curves).groupby("delivery_utc")
            for label, data in json.loads(raw).items():
                book = pd.DataFrame(data)
                book.index = pd.to_datetime(book.delivery_utc, utc=True)
                if len(book) != 480 or len(book.index.unique()) != 24:
                    raise ValueError("Incomplete book")
                for t, group in book.groupby(level=0):
                    hourly = actual.loc[[t]]
                    rest = strip(market.get_group(t), hourly)
                    b = group[group.side == "buy"]
                    s = group[group.side == "sell"]
                    p, bf, sf = clear_many(
                        *rest,
                        b.price_eur_mwh.to_numpy(),
                        b.volume_mw.to_numpy(),
                        s.price_eur_mwh.to_numpy(),
                        s.volume_mw.to_numpy(),
                    )
                    settle = hourly.realised_price_eur_mwh.iloc[0]
                    records.append(
                        dict(
                            t=t,
                            book=label,
                            pnl=(bf - sf) * (settle - p),
                            buy=bf,
                            sell=sf,
                            price=p,
                            settle=settle,
                        )
                    )
    print("Gaps", gaps)
    if not records:
        return
    f = pd.DataFrame(records)
    f.to_parquet(OUT / "scored.parquet")
    d = f.pivot_table(
        index=f.t.dt.normalize(), columns="book", values="pnl", aggfunc="sum"
    )
    d["delta"] = d.orders - d.full_v3
    print(d.round(2).to_string())
    h = (len(d) + 1) // 2
    print(
        "N, native, capped, first/second half edge, edge minus best, worst native/capped",
        len(d),
        d.full_v3.sum(),
        d.orders.sum(),
        d.delta.iloc[:h].sum(),
        d.delta.iloc[h:].sum(),
        d.delta.sum() - d.delta.max(),
        d.full_v3.min(),
        d.orders.min(),
    )


if __name__ == "__main__":
    grade()
