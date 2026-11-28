"""Reprice one 6 MW outer V3 rung to the matching auction bound, under gate-known directional schedules."""

import argparse
import hashlib
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd
from candidate import db
from capped_center import NATIVE
from connection import connect
from frozen import DATA
from native_shadow import native_arrays, trial_shadow
from v5_score import clear_many, strip

OUT = DATA / "marketable-rung"
V5 = DATA / "v5/forward"
FIRST = "2025-10-23"
LAST = "2025-11-03"
RULES = [
    "native",
    "all_buy",
    "all_sell",
    "daylight_buy",
    "physical_sign",
    "morning_buy_afternoon_sell",
    "morning_sell_afternoon_buy",
]


def books(day, receipt):
    """Verify matching V3 and V5 receipts, then form native and marketable price arrays before scoring any curve."""
    base_path = NATIVE / f"ladders-{day}.json"
    if not base_path.exists():
        return
    base = json.loads(base_path.read_text())
    caps = receipt["order_constraints"]
    if (
        caps != base["order_constraints"]
        or caps["max_buy_mw_per_product"] != 60
        or caps["max_sell_mw_per_product"] != 60
        or caps["max_orders_per_side_per_product"] != 10
    ):
        return
    if (
        base["round_id"] != receipt["round_id"]
        or base["game_id"] != receipt["game_id"]
        or pd.Timestamp(base["server_verified_at"]) >= pd.Timestamp(receipt["deadline"])
        or pd.Timestamp(receipt["server_after_book"])
        >= pd.Timestamp(receipt["deadline"])
    ):
        raise ValueError("Invalid baseline identity or deadline")
    file = V5 / f"forecast-{day}.parquet"
    if hashlib.sha256(file.read_bytes()).hexdigest() != receipt["forecast_sha256"]:
        raise ValueError("Forecast digest changed")
    pred = pd.read_parquet(file, columns=["physical_spread"])
    grid = pd.date_range(day, periods=24, freq="h", tz="UTC")
    if not pred.index.equals(grid) or not np.isfinite(pred.physical_spread).all():
        raise ValueError("Invalid physical sign")
    shadow = trial_shadow(
        base["round_id"],
        base["incumbent_acceptance"]["accepted_at"],
        base["logged_deadline"],
    )
    b, s, size = native_arrays(shadow or base["full_v3"], grid)
    if not np.all(size == 6):
        raise ValueError("Expected native ten 6 MW rungs per side")
    bb = b.copy()
    ss = s.copy()
    bb[:, -1] = caps["price_cap_eur_mwh"]
    ss[:, -1] = caps["price_floor_eur_mwh"]
    idx = pd.MultiIndex.from_product([grid, range(10)], names=["t", "rung"])
    q = pd.DataFrame(
        dict(
            buy=b.ravel(),
            sell=s.ravel(),
            buy_aggr=bb.ravel(),
            sell_aggr=ss.ravel(),
            mw=size.ravel(),
            physical_spread=np.repeat(pred.physical_spread.to_numpy(), 10),
        ),
        index=idx,
    )
    return q, hashlib.sha256(base_path.read_bytes()).hexdigest()


def schedule(h, sp):
    """Map every policy to its selected buy, sell or unchanged native primitive."""
    morning = 6 <= h <= 11
    aft = 12 <= h <= 17
    return dict(
        native="native",
        all_buy="buy",
        all_sell="sell",
        daylight_buy="buy" if morning or aft else "native",
        physical_sign="buy" if sp > 0 else "sell",
        morning_buy_afternoon_sell="buy" if morning else "sell" if aft else "native",
        morning_sell_afternoon_buy="sell" if morning else "buy" if aft else "native",
    )


def grade(start, end, prospective):
    """Replay same-size books after exact own-order stripping and separate gross fills, impact and incremental position."""
    out = []
    with db() as conn:
        for d in pd.date_range(start, end, tz="UTC"):
            day = str(d.date())
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            fp = V5 / f"{day}.json"
            if not curve.exists() or not fp.exists():
                continue
            r = json.loads(fp.read_text())
            result = conn.execute(
                "select data from results where complete=1 and round_id=?",
                (r["round_id"],),
            ).fetchone()
            if not result:
                continue
            off = json.loads(result[0])
            if off.get("voided_by"):
                continue
            if prospective:
                proof = OUT / f"{day}.json"
                book = OUT / f"levels-{day}.parquet"
                if not proof.exists():
                    continue
                stamp = json.loads(proof.read_text())
                if stamp["status"] != "captured":
                    continue
                if (
                    stamp["round_id"] != r["round_id"]
                    or stamp["levels_sha256"]
                    != hashlib.sha256(book.read_bytes()).hexdigest()
                    or pd.Timestamp(stamp["server_after_book"])
                    >= pd.Timestamp(r["deadline"])
                ):
                    raise ValueError("Changed prospective source")
                q = pd.read_parquet(book)
            else:
                obj = books(day, r)
                if obj is None:
                    continue
                q = obj[0]
            markets = pd.read_parquet(curve).groupby("delivery_utc")
            obs = pd.DataFrame(off["orders"])
            obs.index = pd.to_datetime(obs.delivery_utc, utc=True)
            for t, g in q.groupby(level=0):
                actual = obs.loc[[t]]
                settle = actual.realised_price_eur_mwh.iloc[0]
                rest = strip(markets.get_group(t), actual)
                vol = g.mw.to_numpy()
                b, s = g.buy.to_numpy(), g.sell.to_numpy()
                by_dir = {}
                for side, bb, ss in [
                    ("native", b, s),
                    ("buy", g.buy_aggr.to_numpy(), s),
                    ("sell", b, g.sell_aggr.to_numpy()),
                ]:
                    p, bf, sf = clear_many(*rest, bb, vol, ss, vol)
                    by_dir[side] = (p, bf, sf, (bf - sf) * (settle - p))
                p0, b0, s0, c0 = by_dir["native"]
                for name, side in schedule(t.hour, g.physical_spread.iloc[0]).items():
                    p, bf, sf, c = by_dir[side]
                    x = bf - sf
                    dx = x - (b0 - s0)
                    impact = x * (p0 - p)
                    out.append(
                        (
                            t,
                            name,
                            c,
                            c - c0,
                            bf,
                            sf,
                            x,
                            dx,
                            p - p0,
                            impact,
                            dx * (settle - p0),
                            settle,
                            p0,
                            p,
                        )
                    )
    if not out:
        print("No released signed book")
        return
    f = pd.DataFrame(
        out,
        columns=[
            "t",
            "name",
            "cash",
            "edge",
            "buy",
            "sell",
            "net",
            "delta_net",
            "delta_clear",
            "entry_impact",
            "position_edge",
            "settle",
            "native_clear",
            "clear",
        ],
    )
    mode = "prospective" if prospective else "reconstructed"
    f.to_parquet(OUT / f"scores-{mode}.parquet")
    if prospective:
        blocks = [("forward", FIRST, LAST)]
    else:
        blocks = [
            ("discovery", "2025-07-31", "2025-08-25"),
            ("check", "2025-08-26", "2025-09-09"),
            ("later", "2025-09-10", "2025-10-15"),
            ("combined", "2025-07-31", "2025-10-15"),
        ]
    report = []
    for block, left, right in blocks:
        g = f[
            (f.t >= pd.Timestamp(left, tz="UTC"))
            & (f.t < pd.Timestamp(right, tz="UTC") + pd.Timedelta(days=1))
        ]
        for name, a in g.groupby("name"):
            day = a.groupby(a.t.dt.normalize())
            e = day.edge.sum()
            c = day.cash.sum()
            turn = a.delta_net.abs().sum()
            report.append(
                dict(
                    block=block,
                    policy=name,
                    days=len(c),
                    cash=c.sum(),
                    gain=e.sum(),
                    less_best=e.sum() - e.max(),
                    win=(e > 0.005).sum(),
                    median=e.median(),
                    worst_cash=c.min(),
                    worst_edge=e.min(),
                    incremental_abs_mwh=turn,
                    both_hours=((a.buy > 0.001) & (a.sell > 0.001)).sum(),
                    impact=a.entry_impact.sum(),
                    changed_price=(a.delta_clear.abs() > 0.0001).sum(),
                    max_price_move=a.delta_clear.abs().max(),
                    stress5=e.sum() - 5 * turn,
                    stress15=e.sum() - 15 * turn,
                )
            )
    tab = pd.DataFrame(report)
    tab.to_parquet(OUT / f"summary-{mode}.parquet")
    print(tab.round(2).to_string(index=False), flush=True)


def capture(c):
    """Seal the native and both replacement primitives plus all switch inputs; verify the server still has the same open round."""
    src = sorted(V5.glob("20??-??-??.json"))[-1]
    r = json.loads(src.read_text())
    day = r["delivery_day"]
    if day < FIRST:
        return
    start = pd.Timestamp(FIRST)
    end = min(pd.Timestamp(day) - pd.Timedelta(days=1), pd.Timestamp(LAST))
    for date in pd.date_range(start, end):
        gap = OUT / f"{date.date()}.json"
        if not gap.exists():
            gap.write_text(json.dumps(dict(day=str(date.date()), status="gap")))
    if day > LAST:
        return
    dest = OUT / f"{day}.json"
    deadline = pd.Timestamp(r["deadline"])
    if dest.exists() or pd.Timestamp.now(tz="UTC") >= deadline - pd.Timedelta(
        seconds=1
    ):
        return
    obj = books(day, r)
    if obj is None:
        return
    q, base_sha = obj
    book = OUT / f"levels-{day}.parquet"
    q.to_parquet(book)
    status = c.get_game_status()
    now = pd.Timestamp(status["server_time"])
    if (
        str(status["game"]["id"]) != r["game_id"]
        or str(status["current_round"]["id"]) != r["round_id"]
        or status["current_round"]["state"] != "open"
        or now >= deadline
    ):
        return
    with dest.open("x") as fp:
        json.dump(
            dict(
                day=day,
                status="captured",
                round_id=r["round_id"],
                game_id=r["game_id"],
                deadline=r["deadline"],
                server_after_book=str(now),
                gate=r["gate"],
                levels_sha256=hashlib.sha256(book.read_bytes()).hexdigest(),
                native_sha256=base_sha,
                forecast_sha256=r["forecast_sha256"],
                rules=RULES,
            ),
            fp,
        )
    print(day, now, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["replay", "watch", "grade"])
    a = p.parse_args()
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if a.action == "watch":
        reg = OUT / "registration.json"
        if not reg.exists():
            reg.write_text(
                json.dumps(
                    dict(
                        start=FIRST,
                        end=LAST,
                        rules=RULES,
                        primary="morning_buy_afternoon_sell",
                        reverse="morning_sell_afternoon_buy",
                        source_sha256=hashlib.sha256(
                            Path(__file__).read_bytes()
                        ).hexdigest(),
                        registered=str(pd.Timestamp.now(tz="UTC")),
                    )
                )
            )
        with connect(timeout=3, max_retries=0) as c:
            while True:
                try:
                    capture(c)
                except Exception as e:
                    print(type(e).__name__, str(e), flush=True)
                time.sleep(0.65)
    elif a.action == "replay":
        grade("2025-07-31", "2025-10-15", False)
    else:
        grade(FIRST, LAST, True)
