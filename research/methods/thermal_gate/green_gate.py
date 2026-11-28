"""Register the rare renewable-shortfall gate and its bounded native-ladder price adjustment prospectively."""

import argparse
import json
import os
import time
from pathlib import Path
import numpy as np
import pandas as pd
from candidate import DAY, db, v
from connection import connect
from frozen import DATA
from notice_routing import NATIVE
from v5 import digest
from v5_score import clear_many, strip

OUT = Path(
    os.environ.get(
        "SFH_GREEN_GATE",
        Path.home() / ".local/state/sfhackathon/research/renewable-shortfall-gate",
    )
)
SPEC = "daily eq_solar_minus_da<0 & eq_wind_minus_da<0 & solar_rev_1h_minus_9h<0 -> native+5 on UTC 06..17"
SOURCE = digest(Path(__file__))


def append(path, data):
    """Publish an immutable day record, including missed/late days, and append to the human-readable event log."""
    if path.exists():
        return
    with path.open("x") as stream:
        json.dump(data, stream, indent=2)
    with (OUT / "decisions.ndjson").open("a") as stream:
        stream.write(json.dumps(data, separators=(",", ":")) + "\n")


def decision(ev):
    """Return the three daily gate signals in MW. Require all 24 products and all four providers for each renewable."""
    signals = {}
    valid = len(ev) == 24 and ev.index.is_unique
    for tech in ["solar", "wind"]:
        da, eq, providers = v._da_weighted(ev, tech)
        valid = (
            valid
            and providers.shape[1] == 4
            and np.isfinite(providers.to_numpy()).all()
        )
        signals[tech + "_equal_minus_da"] = float((eq - da).mean())
    rev = ev["rev_solar_1_9"]
    valid = valid and np.isfinite(rev).all()
    signals["solar_revision"] = float(rev.mean()) if np.isfinite(rev).any() else None
    return signals, bool(valid), bool(valid and all(x < 0 for x in signals.values()))


def catchup(current):
    """Mark elapsed delivery days without any predeadline capture. Never reconstruct paper decisions after the fact."""
    cfg = json.loads((OUT / "registration.json").read_text())
    for d in pd.date_range(pd.Timestamp(cfg["first_day"], tz="UTC"), current - DAY):
        file = OUT / f"{d.date()}.json"
        if file.exists():
            continue
        origin = DATA / "multirow" / f"centers-{d.date()}.json"
        source = json.loads(origin.read_text()) if origin.exists() else {}
        append(
            file,
            dict(
                day=str(d.date()),
                status="gap",
                reason="No registered pair before deadline",
                round_id=source.get("round_id"),
                gate=source.get("gate"),
                deadline=source.get("deadline"),
                recorded=str(pd.Timestamp.now(tz="UTC")),
            ),
        )


def capture(client):
    """Apply one preregistered adjustment to the verified native book, then verify the same auction remains open."""
    paths = sorted((DATA / "multirow").glob("centers-*.json"))
    if not paths:
        return
    origin = json.loads(paths[-1].read_text())
    day = pd.Timestamp(origin["delivery_day"], tz="UTC")
    deadline = pd.Timestamp(origin["deadline"])
    now = pd.Timestamp.now(tz="UTC")
    cfg = OUT / "registration.json"
    if not cfg.exists():
        first = day if now < deadline - pd.Timedelta(seconds=2) else day + DAY
        with cfg.open("x") as stream:
            json.dump(
                dict(
                    rule=SPEC,
                    first_day=str(first.date()),
                    registered_utc=str(now),
                    scope="forward only",
                    missing_inputs="native",
                    source_sha256=SOURCE,
                ),
                stream,
                indent=2,
            )
    schedule = json.loads(cfg.read_text())
    if day < pd.Timestamp(schedule["first_day"], tz="UTC"):
        return
    catchup(day)
    file = OUT / f"{day.date()}.json"
    source = NATIVE / f"ladders-{day.date()}.json"
    if (
        file.exists()
        or not source.exists()
        or now >= deadline - pd.Timedelta(seconds=2)
    ):
        return
    base = json.loads(source.read_text())
    if (
        base["round_id"] != origin["round_id"]
        or pd.Timestamp(base["server_verified_at"]) >= deadline
    ):
        raise ValueError("Native baseline differs from current open round")
    fpath = DATA / "gate-inputs" / f"hourly-{day.date()}.parquet"
    h = pd.read_parquet(fpath)
    ev = h.loc[h.index.normalize() == day]
    values, ready, flag = decision(ev)
    cap = int(origin["order_constraints"]["max_buy_mw_per_product"])
    buy, sell, size = np.asarray(
        next(m for k, m in base["books"].items() if float(k) == cap)["V3_native"]
    )
    caps = origin["order_constraints"]
    nr = int(caps["max_orders_per_side_per_product"])
    grid = pd.DatetimeIndex(pd.to_datetime(base["delivery"], utc=True))
    if not ev.index.equals(grid) or buy.shape != (24, nr):
        raise ValueError("Product grid differs")
    inc = np.where(flag & (grid.hour >= 6) & (grid.hour <= 17), 5.0, 0.0)[:, None]
    idx = pd.MultiIndex.from_product([grid, range(nr)], names=["delivery_utc", "rung"])
    book = pd.DataFrame(
        dict(
            v3_buy=buy.ravel(),
            v3_sell=sell.ravel(),
            buy=(buy + inc)
            .clip(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
            .round(4)
            .ravel(),
            sell=(sell + inc)
            .clip(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
            .round(4)
            .ravel(),
            mw=size.ravel(),
        ),
        index=idx,
    )
    lev = OUT / f"orders-{day.date()}.parquet"
    book.to_parquet(lev)
    after = client.get_game_status()
    if (
        str(after["current_round"]["id"]) != origin["round_id"]
        or after["current_round"]["state"] != "open"
        or after["server_time"] >= deadline
    ):
        return
    append(
        file,
        dict(
            day=str(day.date()),
            status="captured",
            ready=ready,
            flag=flag,
            signals=values,
            game_id=origin["game_id"],
            round_id=origin["round_id"],
            gate=origin["gate"],
            deadline=origin["deadline"],
            server_after_book=str(after["server_time"]),
            cap=cap,
            sha256=digest(lev),
            source_sha256=SOURCE,
            inputs_sha256=digest(fpath),
            baseline_sha256=digest(source),
        ),
    )
    print(day.date(), "flag", flag, "complete", ready, values, flush=True)


def watch():
    OUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                capture(client)
            except Exception as e:
                print(type(e).__name__, str(e), flush=True)
            time.sleep(1.25)


def grade():
    """Grade all eligible books against their original baseline; keep missing days visible in coverage counts."""
    records = []
    summary = []
    with db() as conn:
        for f in sorted(OUT.glob("20??-??-??.json")):
            s = json.loads(f.read_text())
            summary.append(s)
            if s["status"] != "captured":
                continue
            d = pd.Timestamp(s["day"], tz="UTC")
            curve = DATA / f"curves-{d.date()}-{(d+DAY).date()}.parquet"
            row = conn.execute(
                "select data from results where complete=1 and round_id=?",
                (s["round_id"],),
            ).fetchone()
            if not curve.exists() or not row:
                continue
            official = json.loads(row[0])
            a = pd.DataFrame(official["orders"])
            a.index = pd.to_datetime(a.delivery_utc, utc=True)
            if official.get("voided_by") or official["round_id"] != s["round_id"]:
                continue
            prices = OUT / f"orders-{d.date()}.parquet"
            if digest(prices) != s["sha256"] or pd.Timestamp(
                s["server_after_book"]
            ) >= pd.Timestamp(s["deadline"]):
                raise ValueError("Unverified capture")
            q = pd.read_parquet(prices)
            curves = pd.read_parquet(curve).groupby("delivery_utc")
            for t, grid in q.groupby(level=0):
                g = a.loc[[t]]
                rest = strip(curves.get_group(t), g)
                settle = g.realised_price_eur_mwh.iloc[0]
                size = grid.mw.to_numpy()
                scores = []
                for l, r in [("v3_buy", "v3_sell"), ("buy", "sell")]:
                    p, b, sell = clear_many(
                        *rest, grid[l].to_numpy(), size, grid[r].to_numpy(), size
                    )
                    scores.extend(((b - sell) * (settle - p), b + sell))
                records.append((t, s["flag"], s["cap"], *scores))
    f = pd.DataFrame(
        records,
        columns=["time", "flag", "cap", "native", "native_mwh", "shaded", "shaded_mwh"],
    )
    print(
        "registered",
        len(summary),
        "gaps",
        sum(s["status"] == "gap" for s in summary),
        "flags",
        sum(s.get("flag", False) for s in summary),
    )
    if len(f):
        f.to_parquet(OUT / "scores.parquet")
        a = (
            f.groupby([f.time.dt.normalize(), "flag", "cap"])[
                ["native", "shaded", "native_mwh", "shaded_mwh"]
            ]
            .sum()
            .reset_index()
        )
        a["delta"] = a.shaded - a.native
        for cap, g in a.groupby("cap"):
            print(
                cap,
                "settled",
                len(g),
                "flagged",
                int(g.flag.sum()),
                "native, shaded, delta, delta minus best, worst-day native, shaded, stress5 delta",
                np.round(
                    [
                        g.native.sum(),
                        g.shaded.sum(),
                        g.delta.sum(),
                        g.delta.sum() - g.delta.max(),
                        g.native.min(),
                        g.shaded.min(),
                        g.delta.sum() - 5 * (g.shaded_mwh - g.native_mwh).sum(),
                    ],
                    2,
                ),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["watch", "grade"])
    {"watch": watch, "grade": grade}[p.parse_args().action]()
