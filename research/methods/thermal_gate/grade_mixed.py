"""Reconcile an official completed mixed trial against its frozen matched-volume and full V3 books."""

import json, sys
from collections import defaultdict
from pathlib import Path
import hashlib
import pandas as pd
import numpy as np
from auction import remove_team, clear_book
from candidate import db
from frozen import DATA


def levels(orders):
    f = pd.DataFrame(orders)
    f["time"] = pd.to_datetime(f.delivery_utc, utc=True)
    idx = f.set_index(["time", "side"], verify_integrity=True).sort_index()
    if len(idx) != 48 or not (idx.groupby(level=0).size() == 2).all():
        raise ValueError("Expected both sides for each of the 24 hourly products")
    return idx


def grade(path):
    shadow = json.loads(path.read_text())
    rid = shadow["round_id"]
    if str(path.stem) != rid or not shadow.get("used"):
        raise ValueError("This file does not identify an executed physical probe")
    with db() as conn:
        row = conn.execute(
            "select complete,data from results where round_id=?", (rid,)
        ).fetchone()
    if not row or not row[0]:
        raise ValueError("The probe has not fully settled")
    official = json.loads(row[1])
    if official.get("voided_by") or official["round_id"] != rid:
        raise ValueError("Invalid official round")
    own, matched, full = (
        levels(o) for o in [official["orders"], shadow["orders"], shadow["full_v3"]]
    )
    if not own.index.equals(matched.index) or not own.index.equals(full.index):
        raise ValueError("Order grids disagree")
    day = own.index[0][0].normalize()
    receipt = json.loads((DATA / f"forward-{day.date()}.json").read_text())
    prices = DATA / f"forward-{day.date()}.parquet"
    if (
        receipt["round_id"] != rid
        or pd.Timestamp(shadow["captured"]) >= pd.Timestamp(receipt["deadline"])
        or hashlib.sha256(prices.read_bytes()).hexdigest() != receipt["price_sha256"]
    ):
        raise ValueError("Mismatched or late precommitted books")
    paper = pd.read_parquet(prices)
    curves = pd.read_parquet(
        DATA / f"curves-{day.date()}-{(day + pd.Timedelta(days=1)).date()}.parquet"
    ).groupby("delivery_utc")
    policy = shadow.get("policy")
    midpoint = policy == "daytime_midpoint_three_v1"
    if policy is not None and not midpoint:
        raise ValueError(f"Unknown mixed trial policy {policy}")
    totals = defaultdict(float)
    for t, rows in own.groupby(level=0):
        selected = t.hour % 4 == day.date().toordinal() % 4
        if midpoint:
            selected = selected and 6 <= t.hour <= 17
        live, peer, base = (x.loc[t] for x in [own, matched, full])
        for side, col in [("buy", "phys_buy"), ("sell", "phys_sell")]:
            o = live.loc[side]
            m = peer.loc[side]
            b = base.loc[side]
            expected = paper.loc[t, col] if selected else b.price_eur_mwh
            if midpoint and selected:
                expected = float(np.round((expected + b.price_eur_mwh) / 2, 4))
            if (
                abs(o.price_eur_mwh - expected) > 0.000001
                or o.volume_mw != m.volume_mw
                or m.price_eur_mwh != b.price_eur_mwh
                or b.volume_mw != 20
                or ((midpoint or not selected) and o.volume_mw != 20)
            ):
                raise ValueError(f"Published order or shadow mismatch for {t} {side}")
        buy, sell = live.loc["buy"], live.loc["sell"]
        grid = remove_team(
            *curves.get_group(t)[
                ["price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]
            ]
            .to_numpy()
            .T,
            buy,
            sell,
            buy.day_ahead_price_eur_mwh,
        )
        out = {}
        for label, book in [("probe", live), ("matched", peer), ("full_v3", base)]:
            a, b = book.loc["buy"], book.loc["sell"]
            p, bf, sf = clear_book(
                *grid, a.price_eur_mwh, a.volume_mw, b.price_eur_mwh, b.volume_mw
            )
            out[label] = (bf - sf) * (buy.realised_price_eur_mwh - p)
            totals[label] += out[label]
            if selected:
                totals["selected_" + label] += out[label]
        cash = live.pnl_eur.sum()
        if abs(cash - out["probe"]) > 0.03:
            raise ValueError(f"Failed to reproduce official hourly P&L at {t}")
        totals["official"] += cash
        if selected:
            print(t.hour, "UTC", {k: round(v, 2) for k, v in out.items()})
    if abs(totals["official"] - official["score"]["released_pnl_eur"]) > 0.01:
        raise ValueError("Team score does not match booked fills")
    totals["selection_delta"] = totals["selected_probe"] - totals["selected_matched"]
    totals["opportunity_cost_vs_full_v3"] = totals["official"] - totals["full_v3"]
    print(day.date(), rid, {k: round(v, 2) for k, v in totals.items()})


if __name__ == "__main__":
    grade(Path(sys.argv[1]))
