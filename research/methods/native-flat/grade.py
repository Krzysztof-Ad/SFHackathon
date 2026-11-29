"""Value full native or physical hourly books under the registered pre-gate selection rule."""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


def factual_position(hours, ledger):
    """Return accepted net MWh from native results or the actual book used during a trial."""
    pos = hours.v3_net.copy()
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as con:
        for (raw,) in con.execute(
            "select s.data from results s join trial_rounds t using(round_id) where s.complete=1"
        ):
            data = json.loads(raw)
            if data.get("voided_by") or not data.get("orders"):
                continue
            frame = pd.DataFrame(data["orders"])
            frame.index = pd.to_datetime(frame.delivery_utc, utc=True)
            q = frame.energy_mwh.groupby(level=0).sum()
            shared = q.index.intersection(pos.index)
            pos.loc[shared] = q.loc[shared]
    return pos


def results(hours, mask):
    """Calculate matched daily cash, signed feedback, fill stress and parent comparisons."""
    net = hours.v3_net.where(~mask, hours.v5_net)
    native = hours.v3 - 0.01843 * hours.v3_net * (hours.v3_net - hours.actual_net)
    physical = hours.v5 - 0.01843 * hours.v5_net * (hours.v5_net - hours.actual_net)
    chosen = native.where(~mask, physical)
    volume = (net - hours.v3_net).abs()
    raw = hours.v3.where(~mask, hours.v5)
    table = pd.DataFrame(
        dict(
            raw=raw,
            native=hours.v3,
            v5=hours.v5,
            edge=raw - hours.v3,
            feedback_edge=chosen - native,
            feedback_vs_v5=chosen - physical,
            changed_mwh=volume,
            stress5=chosen - native - 5 * volume,
            stress15=chosen - native - 15 * volume,
            selected_hours=mask.astype(int),
        )
    )
    return table.groupby(table.index.date).sum().rename_axis("day")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("hours", "ledger", "output"):
        p.add_argument(arg, type=Path)
    p.add_argument("--receipts", type=Path)
    a = p.parse_args()
    hours = pd.read_csv(a.hours, parse_dates=["hour"]).set_index("hour").sort_index()
    if (
        hours.index.has_duplicates
        or (hours[["v3_queue_width", "v5_queue_width"]].abs() > 0.00201).any().any()
    ):
        raise ValueError("Duplicate or ambiguous hourly book")
    mask = (hours.native_proxy_mw == 0) & (hours.v5_proxy_mw.abs() >= 30 - 1e-9)
    if a.receipts:
        keep = []
        for f in a.receipts.glob("????-??-??.json"):
            r = json.loads(f.read_bytes())
            if max(
                pd.Timestamp(r["captured"]), pd.Timestamp(r["source_utc"])
            ) >= pd.Timestamp(r["deadline"]):
                raise ValueError("Late decision")
            idx = pd.date_range(r["day"], freq="h", periods=24, tz="UTC")
            if not idx.isin(hours.index).all():
                continue
            if (
                not np.array_equal(r["physical"], mask.loc[idx])
                or not np.allclose(r["v5_proxy"], hours.loc[idx, "v5_proxy_mw"])
                or not np.array_equal(
                    r["native_proxy"], hours.loc[idx, "native_proxy_mw"]
                )
            ):
                raise ValueError("Unmatched sealed decision")
            keep.extend(idx)
        hours = hours.loc[sorted(keep)]
        mask = mask.reindex(hours.index)
    if not hours.groupby(hours.index.date).size().eq(24).all():
        raise ValueError("Incomplete day")
    hours["actual_net"] = factual_position(hours, a.ledger)
    daily = results(hours, mask)
    daily.to_csv(a.output, float_format="%.4f")
    print(len(daily), "days", daily.sum().round(1).to_dict())
    print(
        "Excluding two best days, feedback edge",
        round(daily.feedback_edge.sum() - daily.feedback_edge.nlargest(2).sum()),
    )
