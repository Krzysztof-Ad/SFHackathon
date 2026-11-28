"""Capture and grade the original fair-limited 6 MW morning rule on a second sample."""

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

from candidate import db
from frozen import DATA
from morning_limit import variants
from outer_rung import NATIVE, V5, books
from v5_score import clear_many, strip

PEERS = ("aLLMighty aLLMonds", "gex", "Els Quantre Fantàstics")


def load(path):
    """Read one complete local JSON receipt."""
    return json.loads(path.read_text())


def digest(path):
    """Return the SHA-256 of an independently sealed local source."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def book_ranges(output):
    """Keep the original input-frozen and amended book-frozen dates separate."""
    return (load(output / "registration.json")["delivery_days"],
            load(output / "book-window.json")["delivery_days"])


def build(day, receipt):
    """Use the original frozen rule to form all hourly price grids from prior proofs."""
    result = books(day, receipt)
    if result is None:
        return None
    levels, native_sha = result
    forecast = pd.read_parquet(V5 / f"forecast-{day}.parquet", columns=["da", "physical_spread"])
    caps = receipt["order_constraints"]
    rows = []
    for hour, group in levels.groupby(level=0):
        v = variants(hour, group, forecast.loc[hour, "da"], forecast.loc[hour, "physical_spread"],
                     caps["price_cap_eur_mwh"], caps["price_floor_eur_mwh"])
        rows.append({"hour": hour.isoformat(), "mw": group.mw.tolist(),
                     "books": {k: [b.tolist(), s.tolist()] for k, (b, s) in v.items()}})
    return {"day": day, "round_id": receipt["round_id"], "game_id": receipt["game_id"],
            "deadline": receipt["deadline"], "native_sha256": native_sha,
            "forecast_sha256": receipt["forecast_sha256"], "rows": rows}


def capture(output):
    """Freeze derived quotes in the registered open round using existing local proofs."""
    initial, amended = book_ranges(output)
    latest = max(V5.glob("????-??-??.json"), default=None)
    if latest is None:
        raise ValueError(f"Missing frozen V5 forecast receipts under {V5}")
    day = latest.stem
    dest = output / f"book-{day}.json"
    if (day not in initial and day not in amended) or dest.exists():
        return
    receipt = load(latest)
    deadline = pd.Timestamp(receipt["deadline"])
    if pd.Timestamp.now(tz="UTC") >= deadline - pd.Timedelta(seconds=1):
        return
    paper = build(day, receipt)
    now = pd.Timestamp.now(tz="UTC")
    if paper is None or now >= deadline - pd.Timedelta(seconds=1):
        return
    raw = json.dumps({**paper, "capture_time": str(now)}, sort_keys=True)
    temp = dest.with_suffix(".tmp")
    temp.write_text(raw)
    temp.rename(dest)
    print("Frozen", day, now, deadline, hashlib.sha256(raw.encode()).hexdigest(), flush=True)


def grade_day(output, day, reconstruct=False):
    """Verify the native and forecast evidence and reclear all quotes on released competition curves."""
    f = V5 / f"{day}.json"
    receipt = load(f)
    curve = DATA / f"curves-{day}-{(pd.Timestamp(day) + pd.Timedelta(days=1)).date()}.parquet"
    if not curve.exists():
        return []
    path = output / f"book-{day}.json"
    paper = build(day, receipt) if reconstruct else load(path)
    if paper is None:
        raise ValueError(f"Incomplete native gate reference on {day}")
    deadline = pd.Timestamp(receipt["deadline"])
    native = NATIVE / f"ladders-{day}.json"
    if (
        paper["round_id"] != receipt["round_id"]
        or paper["forecast_sha256"] != digest(V5 / f"forecast-{day}.parquet")
        or paper["native_sha256"] != digest(native)
        or not pd.Timestamp(load(native)["server_verified_at"]) < deadline
        or not pd.Timestamp(receipt["server_after_book"]) < deadline
        or (not reconstruct and not pd.Timestamp(paper["capture_time"]) < deadline)
    ):
        raise ValueError(f"Broken paper proof on {day}")
    with db() as conn:
        row = conn.execute("select data from results where round_id=? and complete=1",
                           (paper["round_id"],)).fetchone()
    if row is None:
        return []
    result = json.loads(row[0])
    actual = pd.DataFrame(result["orders"])
    actual.index = pd.to_datetime(actual.delivery_utc, utc=True)
    curves = pd.read_parquet(curve).groupby("delivery_utc")
    if result.get("voided_by") or len(actual) != 480 or len(paper["rows"]) != 24:
        raise ValueError(f"Official complete 480-rung book missing on {day}")
    rows = []
    for item in paper["rows"]:
        t = pd.Timestamp(item["hour"])
        obs = actual.loc[[t]]
        residual = strip(curves.get_group(t), obs)
        settle = obs.realised_price_eur_mwh.iloc[0]
        observed_pos = obs.energy_mwh.sum()
        published = (settle - obs.day_ahead_price_eur_mwh.iloc[0]) * observed_pos
        if abs(obs.pnl_eur.sum() - published) > .01:
            raise ValueError(f"Official signed cash mismatch on {t}")
        volume = np.asarray(item["mw"])
        for name, quotes in item["books"].items():
            price, buy, sell = clear_many(*residual, *[
                np.asarray(quotes[0]), volume, np.asarray(quotes[1]), volume
            ])
            pos = buy-sell
            rows.append((t, name, pos * (settle-price), pos, buy+sell, reconstruct))
        rows.append((t, "official", obs.pnl_eur.sum(), observed_pos, obs.filled_mw.sum(), reconstruct))
    return rows


def hourly_edge(scored):
    """Express each book as a paired edge and turnover against same-hour native V3."""
    pnl = scored.pivot(index="time", columns="policy", values="cash")
    position = scored.pivot(index="time", columns="policy", values="position")
    flow = position.sub(position.native, axis=0).abs()
    return pnl, flow


def summary(scored):
    """Report holdout cash, net-change charges and paired concentration by full day."""
    pnl, flow = hourly_edge(scored)
    daily = pnl.groupby(pnl.index.normalize()).sum()
    charge = flow.groupby(flow.index.normalize()).sum()
    for name in daily:
        cash = daily[name]
        edge = cash - daily.native
        fee5 = edge - 5 * charge[name]
        fee15 = edge - 15 * charge[name]
        print(name, len(cash), "gross", round(cash.sum(), 2), "edge", round(edge.sum(), 2),
              "drop_best", round(edge.sum()-edge.max(), 2), "stress5", round(fee5.sum(), 2),
              "stress5_drop_best", round(fee5.sum()-fee5.max(), 2), "stress15", round(fee15.sum(), 2),
              "stress15_drop_best", round(fee15.sum()-fee15.max(), 2), "worst", round(cash.min(), 2),
              "wins", edge.gt(.005).sum(), "loses", edge.lt(-.005).sum(),
              "incremental_mwh", round(charge[name].sum(), 2), flush=True)


def compare_peers(scored, board):
    """Compare matched noon-to-noon auction cash with observed named aggregate peer returns."""
    pnl, _ = hourly_edge(scored)
    standings = {}
    for path in board.glob("????-??-??.json"):
        data = load(path)
        cutoff = pd.Timestamp(data["as_of_simulated_at"])
        standings[cutoff] = {team["team_name"]: team["released_pnl_eur"] for team in data["entries"]}
    rows = []
    for end in sorted(standings):
        start = end - pd.Timedelta(days=1)
        if start not in standings:
            continue
        intervals = pd.date_range(start, end, inclusive="left", freq="h")
        paper = pnl.reindex(intervals)
        if len(paper.dropna()) != 24:
            continue
        previous, latest = standings[start], standings[end]
        peer_cash = {name: latest[name] - previous[name] for name in PEERS}
        ours = latest["2Good2BeTrue"] - previous["2Good2BeTrue"]
        cash = paper.sum()
        if abs(ours-cash.official) > 1.0:
            raise ValueError(f"Public score and official cash disagree by >€1 on {end}")
        rows.append({"cutoff": end, **cash.to_dict(), **peer_cash})
    return pd.DataFrame(rows)


def grade(output, board):
    """Keep the two prospective date-window results separate and retain settled hourly inputs."""
    initial, amended = book_ranges(output)
    rows = []
    for day in sorted(set(initial+amended)):
        reconstruct = day not in amended
        if not reconstruct and not (output / f"book-{day}.json").exists():
            print("Awaiting capture", day, flush=True)
            continue
        rows.extend(grade_day(output, day, reconstruct))
    if not rows:
        return
    scored = pd.DataFrame(rows, columns=["time", "policy", "cash", "position", "mwh", "reconstructed"])
    day = scored.time.dt.strftime("%Y-%m-%d")
    for name, window in (("original_input_frozen", initial), ("all_books_frozen", amended)):
        block = scored[day.isin(window)]
        print(name, flush=True)
        if not block.empty:
            summary(block)
            block.to_parquet(output / f"{name}.parquet", index=False)
            if board:
                peers = compare_peers(block, board)
                if not peers.empty:
                    print("Public matched releases", len(peers), flush=True)
                    print(peers.select_dtypes(include="number").sum().round(2).to_string())
                    peers.to_csv(output / f"{name}-public-peers.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=900)
    parser.add_argument("--grade", action="store_true")
    parser.add_argument("--board", type=Path)
    args = parser.parse_args()
    if args.grade:
        grade(args.output, args.board)
    else:
        stop = time.monotonic() + args.seconds
        while time.monotonic() < stop:
            try:
                capture(args.output)
            except (OSError, ValueError, KeyError, IndexError) as error:
                print(type(error).__name__, error, flush=True)
            time.sleep(0.75)
