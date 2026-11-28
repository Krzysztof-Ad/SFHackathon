"""Fit a one-split specialist policy on April auctions and replay frozen hourly books.

Pass the thermal-gate research directory containing its 20 MW curve scores,
reconstructed.parquet, and the archive of forward quotes with deadline receipts.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeRegressor

FIT_END = "2025-05-10"
FEATURES = (
    "recent_spread_abs",
    "da_adjustment_abs",
    "spread_forecast",
    "spread_times_trail_sign",
)


def gate_inputs(quotes):
    """Return quantities computable from the receipt before trading, in EUR/MWh."""
    return pd.DataFrame(
        {
            "recent_spread_abs": quotes.trail.abs(),
            "da_adjustment_abs": (quotes.da - quotes.da_static).abs(),
            "spread_forecast": quotes.sp4,
            "spread_times_trail_sign": quotes.sp4 * np.sign(quotes.trail),
        },
        index=quotes.index,
    )


def load_panel(directory, sample, challenger):
    """Match full competition days, equal-cap books, and gate features on hourly UTC products."""
    if sample == "history":
        quotes = pd.read_parquet(directory / "reconstructed.parquet")
    else:
        frames = []
        for path in sorted(directory.glob("forward-*.parquet")):
            receipt = json.loads(path.with_suffix(".json").read_text())
            if pd.Timestamp(receipt["server_after_book"]) >= pd.Timestamp(
                receipt["deadline"]
            ):
                raise ValueError(f"Late input {path.name}")
            if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["price_sha256"]:
                raise ValueError(f"Input changed {path.name}")
            frames.append(pd.read_parquet(path))
        quotes = pd.concat(frames)
    raw = pd.read_parquet(directory / f"scores-{sample}.parquet")
    chosen = raw[raw.method.eq("curves") & raw.name.isin(["v3", challenger])]
    books = chosen.pivot(index="t", columns="name", values=["pnl", "mwh"])
    books.columns = [f"{measure}_{name}" for measure, name in books.columns]
    data = books.join(gate_inputs(quotes), how="inner", validate="one_to_one").dropna()
    counts = data.groupby(data.index.normalize()).pnl_v3.transform("size")
    return data[counts.eq(24)].sort_index()


def train_rule(frame, challenger):
    """Fit one threshold to bounded hourly uplift, retaining leaves profitable without their best day."""
    lift = frame[f"pnl_{challenger}"] - frame.pnl_v3
    tree = DecisionTreeRegressor(max_depth=1, min_samples_leaf=120, random_state=1)
    tree.fit(frame[list(FEATURES)], (lift / 20).clip(-120, 120))
    if tree.tree_.node_count != 3:
        raise ValueError("Too few hours for the registered one-split comparison")
    j = tree.tree_.feature[0]
    rule = {"feature": FEATURES[j], "threshold": float(tree.tree_.threshold[0])}
    below = frame[rule["feature"]] <= rule["threshold"]
    for name, mask in [("below", below), ("above", ~below)]:
        daily = lift.where(mask, 0).groupby(lift.index.normalize()).sum()
        rule[name] = bool(daily.sum() - daily.max() > 0)
    return rule


def select(frame, rule):
    """Choose the specialist for eligible hours, with an explicit V3 fallback for missing inputs."""
    x = frame[rule["feature"]]
    return x.notna() & (
        (x.le(rule["threshold"]) & rule["below"])
        | (x.gt(rule["threshold"]) & rule["above"])
    )


def delayed_winner(frame, challenger):
    """Use the challenger when it won at least four of the seven complete days D−8 through D−2."""
    edge = (
        (frame[f"pnl_{challenger}"] - frame.pnl_v3)
        .groupby(frame.index.normalize())
        .sum()
    )
    calendar = edge.asfreq("D")
    wins = (
        calendar.gt(0.01)
        .where(calendar.notna())
        .astype(float)
        .shift(2)
        .rolling(7)
        .sum()
    )
    return pd.Series(
        wins.reindex(frame.index.normalize()).to_numpy() >= 4, index=frame.index
    )


def summarize(frame, challenger, selection):
    """Return equal-size total, adverse cash, daily downside, and lift excluding the largest win."""
    cash = frame[f"pnl_{challenger}"].where(selection, frame.pnl_v3)
    mw = frame[f"mwh_{challenger}"].where(selection, frame.mwh_v3)
    day = frame.index.normalize()
    daily = cash.groupby(day).sum()
    gain = (cash - frame.pnl_v3).groupby(day).sum()
    return {
        "days": len(daily),
        "hours_enabled": int(selection.sum()),
        "gross": round(cash.sum()),
        "stress5": round((cash - 5 * mw).sum()),
        "worst": round(daily.min()),
        "edge_without_best": round(gain.sum() - gain.max()),
    }


def main(directory, through):
    for challenger in ["thermal", "physical"]:
        history = load_panel(directory, "history", challenger).loc[:FIT_END]
        forward = load_panel(directory, "forward", challenger).loc[:through]
        rule = train_rule(history, challenger)
        print(challenger, "April-trained rule", json.dumps(rule))
        panel = pd.concat([history, forward]).sort_index()
        if not panel.index.is_unique:
            raise ValueError("Historical and forward panels overlap")
        delay = delayed_winner(panel, challenger)
        for label, data in [
            ("development", history),
            ("May16-28", forward.loc["2025-05-16":"2025-05-28"]),
            ("May29+", forward.loc["2025-05-29":]),
        ]:
            if data.empty:
                continue
            modes = {
                "v3": pd.Series(False, index=data.index),
                challenger: pd.Series(True, index=data.index),
                "split": select(data, rule),
                "recent_winner": delay.loc[data.index],
            }
            for name, mask in modes.items():
                print(label, name, summarize(data, challenger, mask))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--through", required=True)
    args = parser.parse_args()
    main(args.directory, args.through)
