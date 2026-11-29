"""Reconstruct August native V3 components and require them to reproduce each live center before attributing errors."""

import argparse
import json
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from candidate import ARCHIVE, DAY, HOUR, db, gates
from frozen import DATA
from ledger import LiveMarketStore
from notice_routing import NATIVE
from physical import error, v3


def audit(days, output=None):
    """Rebuild the native DA and spread; optionally save verified hourly components for a selected period."""
    result = []
    hist = v3.indexed(pd.read_parquet(ARCHIVE / "prices_hourly")).dropna(
        subset=[v3.CLEAR, v3.SETTLE]
    )
    with db() as c:
        st = LiveMarketStore.__new__(LiveMarketStore)
        st._db = c
        st._base_revisions = pd.read_parquet(ARCHIVE / "revisions_hourly_v3.parquet")
        live = st._load_live_from_db()
        rev = st._load_revisions_from_db()
        cm = pd.read_sql(
            "select commodity,delivery_date,price from live_commodities", c
        )
    cm["delivery_date"] = pd.to_datetime(cm.delivery_date, utc=True)
    comm = pd.concat(
        [
            v3.load_commodities(ARCHIVE),
            cm.pivot(index="delivery_date", columns="commodity", values="price"),
        ]
    )
    comm = comm[~comm.index.duplicated(keep="last")]
    physical, _ = gates()
    for ds in days:
        day = pd.Timestamp(ds, tz="UTC")
        cut = day - 36 * HOUR
        previous = live[live.index < day].copy()
        previous.loc[
            previous.index >= cut,
            [v3.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
        ] = np.nan
        train = pd.concat([hist, previous])
        train = train[~train.index.duplicated(keep="last")].sort_index()
        train = v3.attach_revisions(v3.attach_commodities(train, comm), rev)
        mod = v3.fit_settlement(train)
        ctx = pd.concat([hist.tail(21 * 24), previous.tail(21 * 24)]).sort_index()
        ctx = ctx[~ctx.index.duplicated(keep="last")]
        idx = pd.date_range(day, periods=24, freq="h")
        ev = (
            pd.read_parquet(DATA / "gate-inputs" / f"hourly-{ds}.parquet")
            .loc[idx]
            .copy()
        )
        quotes = pd.read_parquet(DATA / f"quotes-gate-{ds}.parquet")
        for k in ["trade_date", "delivery_date"]:
            quotes[k] = pd.to_datetime(quotes[k], utc=True)
        eligible = (
            quotes[(quotes.delivery_date == day) & (quotes.trade_date <= cut)]
            .sort_values("trade_date")
            .groupby("commodity")
            .price.last()
        )
        for k in v3.COMMODITIES:
            ev[k] = eligible[k]
        da, sp, center = v3.predict_components(mod, ev, ctx)
        source = json.loads((NATIVE / f"ladders-{ds}.json").read_text())
        bids, asks, _ = np.asarray(next(iter(source["books"].values()))["V3_native"])
        observed = (bids[:, 0] + asks[:, 0]) / 2
        mismatch = np.max(np.abs(observed - center))
        if mismatch > 0.000051:
            raise ValueError(f"Native center is not verified for {ds}: {mismatch}")
        actual = physical.loc[idx]
        spread = actual[v3.SETTLE] - actual[v3.CLEAR]
        if output is not None:
            result.append(
                pd.DataFrame(
                    dict(
                        native_da=da,
                        native_spread=sp,
                        center=center,
                        realized_da=actual[v3.CLEAR],
                        realized_spread=spread,
                    ),
                    index=idx,
                )
            )
        print(
            ds,
            "maximum native center mismatch",
            round(mismatch, 7),
            "actual/predicted DA; actual/predicted spread",
            np.round([actual[v3.CLEAR].mean(), da.mean(), spread.mean(), sp.mean()], 3),
            "mean actual physical model errors MW",
            error(actual).mean().round().to_dict(),
        )

    if output is not None:
        pd.concat(result).to_parquet(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("days", nargs="+")
    p.add_argument("--components", help="Optional hourly Parquet destination")
    args = p.parse_args()
    with threadpool_limits(limits=1):
        audit(args.days, args.components)
