"""Benchmark the frozen daily shortage probabilities against published spread persistence and native signals."""

import argparse
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from candidate import frozen_training, gates, v
from frozen import DATA
from shortage import OUT, load, target


def morning(h):
    """Return D−1's fully released 00–11 UTC average spread for each D."""
    hourly = (h[v.SETTLE] - h[v.CLEAR]).loc[h.index.hour < 12]
    g = hourly.groupby(hourly.index.normalize())
    return g.mean().where(g.count() == 12).asfreq("D").shift(1)


def report(start, end, prospective):
    """Score complete days by monthly and total discrimination, calibration, threshold recall and paired Brier."""
    from json import loads

    _, proof = load()
    past, _ = frozen_training("physical")
    X = morning(past)
    y = target(past)
    train = X.notna() & y.notna()
    lag_fit = LogisticRegression().fit(X[train].to_numpy().reshape(-1, 1), y[train] > 0)

    def season(index):
        day = 2 * np.pi * index.dayofyear / 365.25
        return np.column_stack([np.sin(day), np.cos(day)])

    released = y.dropna()
    season_fit = LogisticRegression().fit(season(released.index), released > 0)
    h, _ = gates()
    if prospective:
        rows = []
        for path in (OUT / "forward").glob("*.json"):
            row = loads(path.read_text())
            if row["model_sha256"] != proof["model_sha256"] or pd.Timestamp(
                row["server_after_prediction"]
            ) >= pd.Timestamp(row["deadline"]):
                raise ValueError("Late or different prospective classifier")
            rows.append(row)
        if not rows:
            print("No prospective receipts")
            return
        f = pd.DataFrame(rows)
        f.index = pd.to_datetime(f.day, utc=True)
        f["avg_spread"] = target(h).reindex(f.index)
        f = f.loc[f.avg_spread.notna()].sort_index()
    else:
        f = pd.read_parquet(OUT / "retrospective.parquet")
    f = f.loc[start:end].copy()
    if f.empty:
        print("No fully released forecasts for this interval")
        return
    last = morning(h).reindex(f.index)
    f["lag_probability"] = lag_fit.predict_proba(last.to_numpy().reshape(-1, 1))[:, 1]
    f["prior_probability"] = proof["prior"]
    f["season_probability"] = season_fit.predict_proba(season(f.index))[:, 1]
    daily_spread = target(h).asfreq("D")
    previous_events = (
        (daily_spread > 0)
        .where(daily_spread.notna())
        .astype(float)
        .shift(2)
        .rolling(30)
    )
    f["trailing_probability"] = ((previous_events.sum() + 1) / 32).reindex(f.index)
    early = pd.read_parquet(DATA / "physical-reconstructed.parquet")["sp2"]
    captured = [
        pd.read_parquet(path, columns=["sp2"])["sp2"]
        for path in DATA.glob("forward-*.parquet")
        if path.with_suffix(".json").exists() and path.stem[-10:] >= "2025-05-16"
    ]
    signals = pd.concat([early, *captured]).sort_index()
    f["native_sp2"] = signals.groupby(signals.index.normalize()).mean().reindex(f.index)
    f["positive"] = f.avg_spread > 0
    for label, block in [*f.groupby(f.index.strftime("%Y-%m")), ("all", f)]:
        if block.positive.nunique() < 2:
            print(label, "too few classes", len(block))
            continue
        print(
            label,
            len(block),
            int(block.positive.sum()),
            "Brier skill vs prior, vs calibrated D-1 morning",
            np.round(
                [
                    brier_score_loss(block.positive, block.prior_probability)
                    - brier_score_loss(block.positive, block.p),
                    brier_score_loss(block.positive, block.lag_probability)
                    - brier_score_loss(block.positive, block.p),
                ],
                4,
            ),
            "AUC model, morning",
            np.round(
                [
                    roc_auc_score(block.positive, block.p),
                    roc_auc_score(block.positive, block.lag_probability),
                ],
                3,
            ),
        )
        print(
            "Brier model / season-only / trailing 30 fully released days",
            np.round(
                [
                    brier_score_loss(block.positive, block[name])
                    for name in ["p", "season_probability", "trailing_probability"]
                ],
                4,
            ),
        )
        both = block.dropna(subset=["native_sp2"])
        if both.positive.nunique() == 2:
            print(
                "identical dates to native",
                len(both),
                "AUC model, native, morning",
                np.round(
                    [
                        roc_auc_score(both.positive, both[c])
                        for c in ["p", "native_sp2", "lag_probability"]
                    ],
                    3,
                ),
            )
    for label, mask in [
        ("below .35", f.p < 0.35),
        (".35 to .65", f.p.between(0.35, 0.65, inclusive="left")),
        (".65 or above", f.p >= 0.65),
        ("above .5", f.p > 0.5),
    ]:
        a = f[mask]
        if not len(a):
            continue
        print(
            label,
            len(a),
            "issued p, event frequency, severe event fraction and average spread",
            np.round(
                [
                    a.p.mean(),
                    a.positive.mean(),
                    (a.avg_spread >= 20).mean(),
                    a.avg_spread.mean(),
                ],
                3,
            ),
        )
    d = (f.prior_probability - f.positive.astype(float)) ** 2 - (
        f.p - f.positive.astype(float)
    ) ** 2
    # Resample contiguous 7-day blocks. This estimates paired Brier uncertainty while retaining adjacent-day dependence.
    if len(d) >= 14:
        rng = np.random.default_rng(17)
        width = 7
        sums = []
        for _ in range(2000):
            first = rng.integers(
                0, len(d) - width + 1, size=int(np.ceil(len(d) / width))
            )
            indices = (first[:, None] + np.arange(width)).ravel()[: len(d)]
            sums.append(d.iloc[indices].mean())
        print(
            "paired Brier improvement over prior, 95% 7-day block interval",
            np.round(np.quantile(sums, [0.025, 0.975]), 4),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--prospective", action="store_true")
    args = parser.parse_args()
    report(args.start, args.end, args.prospective)
