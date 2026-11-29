"""Select V3 or the €10 V5.2 ladder using only older settled six-hour blocks."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import pandas as pd


def load_scores(directory):
    """Read hourly native and V5.2 cash and signed MW from the two disjoint studies."""
    old = pd.read_parquet(directory / "hourly.parquet")
    old = old[
        (old.method == "native") | ((old.method == "v52") & (old.cap == 10))
    ].copy()
    new = pd.read_parquet(directory / "scores-forward.parquet")
    new = new[new.policy.isin(["native", "v5210"])].copy()
    new["net"] = new.buy - new.sell
    new["method"] = new.policy.replace({"v5210": "v52"})
    scores = pd.concat([old, new], ignore_index=True)
    data = scores.pivot(index="t", columns="method", values=["net", "cash"])
    if data.isna().any().any():
        raise ValueError("Incomplete native and physical comparison")
    data.columns = ["_".join(col) for col in data.columns]
    data["lift"] = data.cash_v52 - data.cash_native
    data["changed"] = (data.net_v52 - data.net_native).abs()
    data["stressed"] = data.lift - 5 * data.changed
    return data


def select(scores, day):
    """Require three profitable weeks by UTC block after €5 per changed net MWh."""
    end = day - pd.Timedelta(days=3)
    start = end - pd.Timedelta(days=28)
    old = scores.loc[(scores.index >= start) & (scores.index < end)].copy()
    old["block"] = old.index.hour // 6
    old["week"] = (old.index - start).days // 7
    buckets = old.groupby(["block", "week"]).stressed.agg(["sum", "count"])
    eligible = buckets["count"].ge(24)
    profitable = (eligible & buckets["sum"].gt(0)).groupby(level=0).sum()
    total = buckets["sum"].where(eligible, 0).groupby(level=0).sum()
    return [
        int(block)
        for block in range(4)
        if profitable.get(block, 0) >= 3 and total.get(block, 0) > 0
    ]


def replay(scores):
    """Print realized paired results on each available full day, including unchanged days."""
    rows = []
    for day, hours in scores.groupby(scores.index.normalize()):
        if len(hours) != 24:
            raise ValueError(f"Incomplete delivery day {day}")
        active = (
            hours.index.hour.to_series(index=hours.index)
            .floordiv(6)
            .isin(select(scores, day))
        )
        rows.append(
            {
                "date": day,
                "hours_switched": int(active.sum()),
                "native": hours.cash_native.sum(),
                "whole_lift": hours.lift.sum(),
                "router_lift": hours.lift[active].sum(),
                "changed": hours.changed[active].sum(),
            }
        )
    return pd.DataFrame(rows).set_index("date")


def capture(directory, output, first, last):
    """Seal the selected 24-product paper book once the matching source book and gate are verified."""
    from sfhackathon import connect
    from sf_hackathon_client import APIError

    first, last = pd.Timestamp(first).date(), pd.Timestamp(last).date()
    output.mkdir(exist_ok=True, parents=True)
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                status = client.get_game_status()
                current = status.get("current_round") or {}
                day = current.get("delivery_day")
                if day and day > last:
                    return
                if not day or day < first or current.get("state") != "open":
                    time.sleep(2)
                    continue
                dest = output / f"{day}.json"
                source = directory / "forward" / f"{day}.json"
                if dest.exists() or not source.exists():
                    time.sleep(1)
                    continue
                receipt = json.loads(source.read_bytes())
                path = source.with_name(f"levels-{day}.parquet")
                raw = path.read_bytes()
                deadline = pd.Timestamp(current["submission_deadline"])
                if (
                    receipt["round_id"] != str(current["id"])
                    or receipt["game_id"] != str(status["game"]["id"])
                    or pd.Timestamp(receipt["deadline"]) != deadline
                    or pd.Timestamp(receipt["server_after_book"]) >= deadline
                    or hashlib.sha256(raw).hexdigest() != receipt["levels_sha256"]
                ):
                    raise ValueError(f"Invalid source proof for {day}")
                from io import BytesIO

                book = pd.read_parquet(BytesIO(raw))
                ts = pd.Timestamp(day, tz="UTC")
                expected = pd.MultiIndex.from_product(
                    [pd.date_range(ts, periods=24, freq="h"), range(10)]
                )
                if not book.index.equals(expected) or not book.mw.eq(6).all():
                    raise ValueError(f"Unexpected order grid for {day}")
                active = select(load_scores(directory), ts)
                mask = (book.index.get_level_values(0).hour // 6).isin(active)
                quotes = book[["mw", "native_buy", "native_sell"]].copy()
                quotes.loc[mask, ["native_buy", "native_sell"]] = book.loc[
                    mask, ["v5210_buy", "v5210_sell"]
                ].to_numpy()
                after = client.get_game_status()
                if (
                    str(after["current_round"]["id"]) == receipt["round_id"]
                    and after["current_round"]["state"] == "open"
                    and after["server_time"] < current["submission_deadline"]
                ):
                    record = {
                        "day": str(day),
                        "round": receipt["round_id"],
                        "blocks": active,
                        "server": after["server_time"].isoformat(),
                        "deadline": deadline.isoformat(),
                        "source_sha256": receipt["levels_sha256"],
                        "quotes": quotes.to_numpy().tolist(),
                    }
                    scratch = dest.with_suffix(".tmp")
                    scratch.write_text(json.dumps(record, allow_nan=False))
                    scratch.replace(dest)
                    print(day, active, flush=True)
            except (APIError, OSError, ValueError, KeyError) as error:
                print(type(error).__name__, str(error)[:120], flush=True)
            time.sleep(2)


def grade_captures(directory, gates, first, last):
    """Grade captured choices using the exact signed V5.2 and native price grids and settled cash."""
    scores = load_scores(directory)
    rows = []
    for day in pd.date_range(first, last, tz="UTC"):
        label = str(day.date())
        record = json.loads((gates / f"{label}.json").read_bytes())
        path = directory / "forward" / f"levels-{label}.parquet"
        receipt = json.loads(path.with_name(f"{label}.json").read_bytes())
        if (
            record["round"] != receipt["round_id"]
            or record["deadline"] != pd.Timestamp(receipt["deadline"]).isoformat()
            or not pd.Timestamp(receipt["server_after_book"])
            <= pd.Timestamp(record["server"])
            < pd.Timestamp(record["deadline"])
            or record["source_sha256"] != receipt["levels_sha256"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != record["source_sha256"]
        ):
            raise ValueError(f"Failed gate proof for {label}")
        levels = pd.read_parquet(path)
        mask = (levels.index.get_level_values(0).hour // 6).isin(record["blocks"])
        chosen = levels[["mw", "native_buy", "native_sell"]].copy()
        chosen.loc[mask, ["native_buy", "native_sell"]] = levels.loc[
            mask, ["v5210_buy", "v5210_sell"]
        ].to_numpy()
        if chosen.to_numpy().tolist() != record["quotes"]:
            raise ValueError(f"Captured quotes differ for {label}")
        hours = scores.loc[pd.date_range(day, periods=24, freq="h")].copy()
        selected = (hours.index.hour // 6).isin(record["blocks"])
        hours["router"] = hours.cash_native.where(~selected, hours.cash_v52)
        hours["changed_mwh"] = hours.changed.where(selected, 0)
        hours["selected"] = selected
        rows.append(
            hours[["cash_native", "cash_v52", "router", "changed_mwh", "selected"]]
        )
    return pd.concat(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--capture", nargs=2, metavar=("FIRST", "LAST"))
    parser.add_argument("--grade", nargs=3, metavar=("GATES", "FIRST", "LAST"))
    args = parser.parse_args()
    if args.capture:
        capture(args.data, args.output, *args.capture)
    elif args.grade:
        directory, first, last = args.grade
        grade_captures(args.data, Path(directory), first, last).to_csv(
            args.output, index_label="hour"
        )
    else:
        replay(load_scores(args.data)).to_csv(args.output, float_format="%.4f")
