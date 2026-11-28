"""Reclear V5 and baseline books on released curves, including the actual book reinsertion."""

import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from candidate import db
from frozen import DATA
from native_shadow import native_arrays, trial_shadow
from v5 import OUT, digest, orders


# Auction clearing copied from 9ba2623:research/methods/replay_v3_allocation_curves.py
def clear_many(prices, supply, demand, bl, bv, sl, sv):
    """Return clearing EUR/MWh and total team buy and sell fills in MW, historical-first at a tie."""
    buy_active = bv > 0
    sell_active = sv > 0
    bl, bv = bl[buy_active], bv[buy_active]
    sl, sv = sl[sell_active], sv[sell_active]
    grid = np.union1d(prices, np.r_[bl, sl])
    hs = np.r_[0.0, supply][np.searchsorted(prices, grid, side="right")]
    hd = np.r_[demand, 0.0][np.searchsorted(prices, grid, side="left")]
    added_s = (grid[:, None] >= sl) @ sv
    added_d = (grid[:, None] <= bl) @ bv
    supply_total = hs + added_s
    demand_total = hd + added_d
    i = int(np.argmax(supply_total >= np.r_[demand_total[1:], 0.0]))
    price = grid[i]
    volume = min(supply_total[i], demand_total[i])
    # At every strictly better rung all team volume there fills. On the clearing rung the
    # remaining volume uses historical-first priority, consistent with the single-row engine.
    buy = float(
        bv[bl > price].sum()
        + np.clip(volume - hd[i] - bv[bl > price].sum(), 0.0, bv[bl == price].sum())
    )
    sell = float(
        sv[sl < price].sum()
        + np.clip(volume - hs[i] - sv[sl < price].sum(), 0.0, sv[sl == price].sum())
    )
    return price, buy, sell


def strip(curve, actual):
    """Remove every submitted order and verify the official cleared price, gross side fills and signed cash."""
    raw = curve[
        ["price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]
    ].sort_values("price_eur_mwh", kind="stable")
    g = raw.groupby("price_eur_mwh")
    prices = g.size().index.to_numpy()
    supply = g.cumulative_supply_mw.max().to_numpy()
    demand = g.cumulative_demand_mw.max().to_numpy()
    buy = actual[actual.side == "buy"]
    sell = actual[actual.side == "sell"]
    b, bv = buy.price_eur_mwh.to_numpy(), buy.volume_mw.to_numpy()
    s, sv = sell.price_eur_mwh.to_numpy(), sell.volume_mw.to_numpy()
    supply = supply - (prices[:, None] >= s) @ sv
    demand = demand - (prices[:, None] <= b) @ bv
    if (
        min(np.diff(supply).min(), (-np.diff(demand)).min(), supply.min(), demand.min())
        < -0.002
    ):
        raise ValueError("Actual removes more volume than the released curves contain")
    keep = (np.diff(supply, prepend=0) > 0.0005) | (-np.diff(demand, append=0) > 0.0005)
    residual = prices[keep], supply[keep], demand[keep]
    p, buy_fill, sell_fill = clear_many(*residual, b, bv, s, sv)
    expected = (
        actual.day_ahead_price_eur_mwh.iloc[0],
        buy.filled_mw.sum(),
        sell.filled_mw.sum(),
    )
    if np.max(np.abs(np.array([p, buy_fill, sell_fill]) - expected)) > 0.002:
        raise ValueError(
            "Official price/fills failed for " + str(actual.delivery_utc.iloc[0])
        )
    return residual


def native_orders(f, cap, rows):
    """Construct the pinned V3 evenly sized native ladder around the supplied V3 or alternative center."""
    width = 4.5 + 30.5 * np.linspace(0, 1, rows) ** 1.35
    center = f.center.to_numpy()[:, None]
    return (
        (center - width).clip(-500, 1200).round(4),
        (center + width).clip(-500, 1200).round(4),
        np.full((len(f), rows), cap / rows),
    )


def arrays(f, cap, rows):
    a = orders(f, cap, rows)
    return tuple(a[k].to_numpy().reshape(len(f), rows) for k in ["buy", "sell", "mw"])


def score(start, end, prospective, native_dir):
    """Compare three center families under identical widths and V3-native widths at 20, 60 and 180 MW."""
    with db() as c:
        raw = [
            json.loads(r[0])
            for r in c.execute("select data from results where complete=1")
        ]
    official = {}
    for round_result in raw:
        if round_result.get("voided_by") or not round_result["orders"]:
            continue
        a = pd.DataFrame(round_result["orders"])
        a["source_round"] = round_result["round_id"]
        a["time"] = pd.to_datetime(a.delivery_utc, utc=True)
        official.update(dict(tuple(a.groupby("time"))))
    marks = pd.read_parquet(DATA / "scores-forward.parquet")
    v3 = marks[(marks.method == "curves") & (marks.name == "v3")].set_index("t")
    rows = []
    for day in pd.date_range(start, end, tz="UTC"):
        d = day.date()
        path = (
            OUT
            / ("forward" if prospective else "retrospective")
            / (f"forecast-{d}.parquet" if prospective else f"{d}.parquet")
        )
        if not path.exists():
            continue
        registered_untrailed = False
        published_cap = None
        native_paper = None
        native_levels = None
        if prospective:
            receipt = path.with_name(f"{d}.json")
            if not receipt.exists():
                continue
            proof = json.loads(receipt.read_text())
            published_cap = int(proof["order_constraints"]["max_buy_mw_per_product"])
            captured_levels = path.with_name(f"orders-{d}.parquet")
            raw_levels = path.with_name(f"orders-no-trail-{d}.parquet")
            registered_untrailed = "no_trail_sha256" in proof
            if registered_untrailed and digest(raw_levels) != proof["no_trail_sha256"]:
                raise ValueError("Registered untrailed book changed")
            if digest(captured_levels) != proof["orders_sha256"]:
                raise ValueError("Registered order levels changed")
            if digest(path) != proof["forecast_sha256"] or pd.Timestamp(
                proof["server_after_book"]
            ) >= pd.Timestamp(proof["deadline"]):
                raise ValueError("Invalid V5 prospective forecast")
        curve_path = DATA / f"curves-{d}-{(day+pd.Timedelta(days=1)).date()}.parquet"
        if not curve_path.exists():
            continue
        curves = pd.read_parquet(curve_path).groupby("delivery_utc")
        f = pd.read_parquet(path)
        if not all(t in official and t in curves.groups for t in f.index):
            continue
        if prospective:
            if any(
                official[t].source_round.iloc[0] != proof["round_id"] for t in f.index
            ):
                raise ValueError(
                    "Registered forecast and actual settlement round differ"
                )
            caps = proof["order_constraints"]
            expected = orders(
                f,
                published_cap,
                caps["max_orders_per_side_per_product"],
                caps["price_floor_eur_mwh"],
                caps["price_cap_eur_mwh"],
            )
            if not expected.equals(pd.read_parquet(captured_levels)):
                raise ValueError("Replay differs from the registered phase book")
        native = f.copy()
        if f.index.isin(v3.index).all():
            base = v3.loc[f.index]
            native["center"] = (base.limit_buy + base.limit_sell) / 2
        else:
            source = native_dir / f"ladders-{d}.json"
            if not source.exists():
                continue
            native_paper = json.loads(source.read_text())
            if native_paper["round_id"] != official[f.index[0]].source_round.iloc[
                0
            ] or pd.Timestamp(native_paper["server_verified_at"]) >= pd.Timestamp(
                native_paper["logged_deadline"]
            ):
                raise ValueError("V3 native shadow round or time differs")
            reference = (
                trial_shadow(
                    native_paper["round_id"],
                    native_paper["incumbent_acceptance"]["accepted_at"],
                    native_paper["logged_deadline"],
                )
                or native_paper["full_v3"]
            )
            native_levels = native_arrays(reference, f.index)
            full = pd.DataFrame(reference)
            full.index = pd.to_datetime(full.delivery_utc, utc=True)
            near_buy = full[full.side == "buy"].groupby(level=0).price_eur_mwh.max()
            near_sell = full[full.side == "sell"].groupby(level=0).price_eur_mwh.min()
            native["center"] = (near_buy + near_sell) / 2
        phys = f.copy()
        paper = DATA / f"forward-{d}.parquet"
        if paper.exists():
            original = pd.read_parquet(paper)
            phys["center"] = original.da + (2 * original.sp2).clip(-35, 35)
        else:
            original = pd.read_parquet(DATA / "multirow" / f"centers-{d}.parquet")
            phys["center"] = original.center
        grid = {t: strip(curves.get_group(t), official[t]) for t in f.index}
        for cap, nr in [(20, 1), (60, 10), (180, 10)]:
            if prospective and cap != published_cap:
                continue
            buckets = {
                "v3_native": native_orders(native, cap, nr),
                "v3_tight": arrays(native, cap, nr),
                "physical_tight": arrays(phys, cap, nr),
                "v5_native": native_orders(f, cap, nr),
                "v5": arrays(f, cap, nr),
            }
            if native_levels is not None and cap == int(
                native_paper["order_constraints"]["max_buy_mw_per_product"]
            ):
                buckets["v3_native"] = native_levels
            if not prospective or registered_untrailed:
                # Hold the V5 model/widths fixed to isolate its 25% late-publication carry.
                raw = f.assign(center=f.da + (f.physical_spread / 0.45).clip(-35, 35))
                buckets["v5_no_trail"] = arrays(raw, cap, nr)
                buckets["v5_no_trail_native"] = native_orders(raw, cap, nr)
                clipped = native.assign(
                    center=native.center + (raw.center - native.center).clip(-5, 5)
                )
                if native_levels is not None and cap == int(
                    native_paper["order_constraints"]["max_buy_mw_per_product"]
                ):
                    buy, sell, volumes = native_levels
                    change = (
                        (raw.center - native.center)
                        .clip(-5, 5)
                        .round(4)
                        .to_numpy()[:, None]
                    )
                    buckets["v5_no_trail_native_cap5"] = (
                        np.round(buy + change, 4),
                        np.round(sell + change, 4),
                        volumes,
                    )
                else:
                    buckets["v5_no_trail_native_cap5"] = native_orders(clipped, cap, nr)
                if registered_untrailed and not orders(raw, cap, nr).equals(
                    pd.read_parquet(raw_levels)
                ):
                    raise ValueError(
                        "Untrailed replay differs from the registered book"
                    )
            for label, (buys, sells, volumes) in buckets.items():
                for i, t in enumerate(f.index):
                    actual = official[t]
                    settlement = actual.realised_price_eur_mwh.iloc[0]
                    observed_da = actual.day_ahead_price_eur_mwh.iloc[0]
                    p, b, s = clear_many(
                        *grid[t], buys[i], volumes[i], sells[i], volumes[i]
                    )
                    qty = b - s
                    rows.append(
                        (
                            t,
                            cap,
                            label,
                            qty * (settlement - p),
                            b + s,
                            qty,
                            p,
                            settlement,
                            abs(p - observed_da),
                        )
                    )
    if not rows:
        print("No matched full days")
        return
    scores = pd.DataFrame(
        rows,
        columns=[
            "time",
            "cap",
            "model",
            "pnl",
            "mwh",
            "position",
            "clearing",
            "settlement",
            "price_change",
        ],
    )
    scores.to_parquet(
        OUT
        / ("scored-forward.parquet" if prospective else "scored-retrospective.parquet")
    )
    for cap, q in scores.groupby("cap"):
        daily = q.pivot_table(
            index=q.time.dt.normalize(), columns="model", values="pnl", aggfunc="sum"
        )
        print(
            "cap",
            cap,
            "days",
            len(daily),
            daily.index.min().date(),
            daily.index.max().date(),
            flush=True,
        )
        for label in daily:
            active = daily.loc[daily[label].notna()]
            d = active[label] - active.v3_native
            a, b = np.array_split(d.to_numpy(), 2)
            x = q[q.model == label]
            print(
                label,
                len(active),
                "matched days; total, vs-v3, early/late delta, minus-best, worst, median, stress5, feedback1",
                np.round(
                    [
                        active[label].sum(),
                        d.sum(),
                        a.sum(),
                        b.sum(),
                        d.sum() - d.max(),
                        active[label].min(),
                        active[label].median(),
                        (x.pnl - 5 * x.mwh).sum(),
                        (x.pnl - x.position.abs() * x.price_change).sum(),
                    ],
                    1,
                ).tolist(),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--prospective", action="store_true")
    p.add_argument(
        "--native-dir",
        type=Path,
        default=Path.home()
        / ".local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper",
    )
    a = p.parse_args()
    score(a.start, a.end, a.prospective, a.native_dir)
