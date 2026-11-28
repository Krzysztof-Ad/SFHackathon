"""Estimate the probability that mean daily settlement exceeds mean clearing from gate-visible weather alone."""

import argparse
import hashlib
import json
from pathlib import Path
import pickle
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from candidate import CUT, DAY, frozen_training, gates, v
from connection import connect
from frozen import DATA
from physical import error

OUT = DATA / "shortage"


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def daily_features(h):
    """Compute one row per delivery day. Realized physicals enter via strictly earlier released products only."""
    days = h.index.normalize()
    levels = {}
    for name in ["load", "wind", "solar"]:
        da, eq, providers = v._da_weighted(h, name)
        levels[name] = da
        levels[name + "_truth_minus_da"] = eq - da
        levels[name + "_dispersion"] = providers.std(axis=1)
        levels[name + "_revision"] = h["rev_" + name + "_1_9"]
    levels["residual"] = levels["load"] - levels["wind"] - levels["solar"]
    levels["util"] = levels["residual"] / h.thermal_announced_mw.clip(lower=1)
    levels["thermal"] = h.thermal_announced_mw
    frame = pd.DataFrame(levels, index=h.index)
    daily = frame.groupby(days).mean()
    daily["wind_change"] = daily.wind.diff()
    daily["solar_change"] = daily.solar.diff()
    daily["therm_change"] = daily.thermal.diff()
    daily["util_floor_fraction"] = (frame.util <= 0.185).groupby(days).mean()
    daily["util_peak"] = frame.util.groupby(days).max()
    # Reindex by actual dates before shifting. Missing days cannot masquerade as D-1/D-2.
    daily = daily.asfreq("D")
    truth = error(h)
    for label, eligible, delay in [
        ("prev_morning", h.index.hour < 12, 1),
        ("two_days", np.ones(len(h), dtype=bool), 2),
    ]:
        x = truth[eligible].groupby(days[eligible])
        required = 12 if delay == 1 else 24
        complete = x.mean().where(x.count() == required)
        daily = daily.join(
            complete.reindex(daily.index).shift(delay).add_prefix(label + "_")
        )
    return daily


def target(h):
    """Return the daily mean spread after all 24 hourly products have settled."""
    g = (h[v.SETTLE] - h[v.CLEAR]).groupby(h.index.normalize())
    return g.mean().where(g.count() == 24)


def fit():
    """Fit a fixed regularized logistic model on complete through-March labels and seal its training receipt."""
    h, _ = frozen_training("physical")
    y = target(h).dropna()
    X = daily_features(h).reindex(y.index)
    model = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegression(C=0.1, max_iter=1000, random_state=17),
    ).fit(X, y > 0)
    OUT.mkdir(mode=0o700, exist_ok=True)
    file = OUT / "logistic.pkl"
    file.write_bytes(pickle.dumps(model))
    proof = dict(
        trained_before=str(CUT),
        last_delivery=str(y.index.max().date()),
        days=len(y),
        event_count=int((y > 0).sum()),
        prior=float((y > 0).mean()),
        model_sha256=fingerprint(file),
        features=list(X.columns),
        source_sha256=fingerprint(Path(__file__)),
        registered_at=datetime.now(timezone.utc).isoformat(),
    )
    (OUT / "fit.json").write_text(json.dumps(proof, indent=2))
    return model, proof


def load():
    """Read the sealed model after checking its fitted bytes and feature source against the local receipt."""
    proof = json.loads((OUT / "fit.json").read_text())
    file = OUT / "logistic.pkl"
    if (
        fingerprint(file) != proof["model_sha256"]
        or fingerprint(Path(__file__)) != proof["source_sha256"]
    ):
        raise ValueError("Frozen probability model or feature source changed")
    return pickle.loads(file.read_bytes()), proof


def offline():
    """Score months after the frozen cutoff, preferring the original gate snapshot wherever available."""
    model, proof = load()
    h, _ = gates()
    X = daily_features(h)
    y = target(h)
    complete = y[(y.index > CUT) & y.notna()].index
    rows = []
    for date in complete:
        original = DATA / "gate-inputs" / f"hourly-{date.date()}.parquet"
        xx = (
            daily_features(pd.read_parquet(original)).loc[[date]]
            if original.exists()
            else X.loc[[date]]
        )
        p = float(model.predict_proba(xx[proof["features"]])[0, 1])
        rows.append(dict(day=date, p=p, avg_spread=y[date], snapshot=original.exists()))
    out = pd.DataFrame(rows).set_index("day")
    out.to_parquet(OUT / "retrospective.parquet")
    for label, g in [*list(out.groupby(out.index.strftime("%Y-%m"))), ("all", out)]:
        if len(g) < 2 or (g.avg_spread > 0).nunique() < 2:
            continue
        truth = g.avg_spread > 0
        prior = np.repeat(proof["prior"], len(g))
        print(
            label,
            len(g),
            int(truth.sum()),
            "mean_p, auc, brier, prior_brier, logloss, prior, corr",
            np.round(
                [
                    g.p.mean(),
                    roc_auc_score(truth, g.p),
                    brier_score_loss(truth, g.p),
                    brier_score_loss(truth, prior),
                    log_loss(truth, g.p),
                    log_loss(truth, prior),
                    g.p.corr(g.avg_spread),
                ],
                4,
            ),
        )
        group = pd.cut(
            g.p, [-1, 0.35, 0.65, 2], labels=["low", "middle", "high"], right=False
        )
        print(
            g.assign(event=truth)
            .groupby(group, observed=True)
            .agg(
                n=("p", "size"),
                p=("p", "mean"),
                events=("event", "mean"),
                mean_spread=("avg_spread", "mean"),
            )
            .round(3)
        )


def watch():
    """Record daily probabilities from the shared gate snapshot and obtain a post-prediction status timestamp."""
    model, proof = load()
    dest = OUT / "forward"
    dest.mkdir(exist_ok=True, mode=0o700)
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                sources = sorted((DATA / "gate-inputs").glob("hourly-*.parquet"))
                if sources:
                    path = sources[-1]
                    day = pd.Timestamp(path.stem[7:], tz="UTC")
                    original = DATA / f"forward-{day.date()}.json"
                    if not original.exists():
                        original = DATA / "multirow" / f"centers-{day.date()}.json"
                    file = dest / f"{day.date()}.json"
                    if original.exists() and not file.exists():
                        source = json.loads(original.read_text())
                        if pd.Timestamp.now(tz="UTC") < pd.Timestamp(
                            source["deadline"]
                        ):
                            x = daily_features(pd.read_parquet(path)).loc[
                                [day], proof["features"]
                            ]
                            p = float(model.predict_proba(x)[0, 1])
                            after = client.get_game_status()
                            if (
                                str(after["current_round"]["id"]) == source["round_id"]
                                and after["current_round"]["state"] == "open"
                                and after["server_time"]
                                < pd.Timestamp(source["deadline"])
                            ):
                                res = dict(
                                    round_id=source["round_id"],
                                    day=str(day.date()),
                                    gate=source["gate"],
                                    deadline=source["deadline"],
                                    p=p,
                                    server_after_prediction=str(after["server_time"]),
                                    model_sha256=proof["model_sha256"],
                                    gate_inputs_sha256=fingerprint(path),
                                    source_receipt_sha256=fingerprint(original),
                                )
                                tmp = file.with_suffix(".pending")
                                tmp.write_text(json.dumps(res, indent=2))
                                tmp.replace(file)
                                print(
                                    day.date(),
                                    round(p, 4),
                                    after["server_time"],
                                    flush=True,
                                )
            except Exception as exc:
                print(type(exc).__name__, str(exc), flush=True)
            time.sleep(1.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fit", "offline", "watch"])
    {"fit": fit, "offline": offline, "watch": watch}[parser.parse_args().action]()
