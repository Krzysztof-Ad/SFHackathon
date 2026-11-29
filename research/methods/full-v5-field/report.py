"""Report daily cash, calibration and reconciled noon returns for the original V5 switch."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from switch import DAY, LEADERS, TEAM


def summarize(sample):
    """Report cash, peak-to-trough losses and forecast accuracy for one set of deliveries."""
    win = sample.v5 > sample.v3
    chosen = sample.probability.gt(0.5)
    cash = pd.DataFrame(
        dict(v3=sample.v3, v5=sample.v5, switch=sample.v3.where(~chosen, sample.v5))
    )
    cash["v5_stress"] = cash.v5 - 5 * sample.changed
    cash["switch_stress"] = cash["switch"] - 5 * sample.changed * chosen
    cumulative = cash.cumsum()
    drawdown = cumulative.cummax().clip(lower=0) - cumulative
    return dict(
        days=len(sample),
        chose_v5=int(chosen.sum()),
        v5_wins=int(win.sum()),
        correct=int((chosen == win).sum()),
        brier=((sample.probability - win) ** 2).mean(),
        base_brier=((sample.base - win) ** 2).mean(),
        **cash.sum().to_dict(),
        **{f"{c}_drawdown": drawdown[c].max() for c in cash},
    )


def noon_results(hours, sample, board):
    """Align each delivery choice to its hours, and only compare 24-hour noon windows."""
    frame = hours.join(
        sample.probability.rename("p"), on=hours.index.normalize()
    ).dropna(subset=["p"])
    frame["switch"] = frame.v3.where(frame.p.le(0.5), frame.v5)
    frame["switch_cost"] = 5 * frame.changed * frame.p.gt(0.5)
    frame["v5_cost"] = 5 * frame.changed
    grouped = frame.groupby((frame.index - DAY / 2).floor("D") + 1.5 * DAY)
    data = (
        grouped[["actual", "v3", "v5", "switch", "switch_cost", "v5_cost"]]
        .sum()
        .loc[grouped.size().eq(24)]
    )
    for cut in data.index:
        levels = []
        for t in [cut - DAY, cut]:
            source = json.loads((board / f"{t.date()}.json").read_bytes())
            if (
                pd.Timestamp(source["as_of_simulated_at"]) != t
                or source["history_revision"] != 0
            ):
                raise ValueError(f"Wrong scoreboard at {t}")
            levels.append(
                {e["team_name"]: e["released_pnl_eur"] for e in source["entries"]}
            )
        public = pd.DataFrame(levels).diff().iloc[-1]
        data.loc[cut, "actual_board"] = public[TEAM]
        for team in LEADERS:
            data.loc[cut, team] = public[team]
        peers = public.drop(labels=TEAM)
        data.loc[cut, "field_positive"] = peers.gt(0).sum()
        data.loc[cut, "field_negative"] = peers.lt(0).sum()
    return data


def report(args):
    """Write same-day decisions, retrospective transitions, paper metrics and matched public windows."""
    here = args.folder
    training = pd.read_csv(
        here / "historical.csv", index_col="delivery", parse_dates=True
    )
    historical = training[training.n >= 30].copy()
    hours = pd.read_csv(here / "hours.csv", index_col="hour", parse_dates=True)
    win = training.v5.gt(training.v3)
    # A missing intervening date breaks a run and cannot create a measured transition.
    prior = win.reindex(win.index - DAY)
    prior.index = win.index
    change = win.ne(prior) & prior.notna()
    subsets = {
        "historical": historical,
        "historical_recent": historical.loc["2026-01-17":],
        "historical_transition": historical[change.reindex(historical.index)],
    }
    for label, rows in historical.groupby(
        pd.cut(historical.probability, [0, 0.4, 0.5, 0.6, 1], include_lowest=True),
        observed=True,
    ):
        subsets[f"probability_{label}"] = rows
    outcome = historical.v5.gt(historical.v3)
    dates = historical.index.to_series()
    runs = (outcome.ne(outcome.shift()) | dates.diff().ne(DAY)).cumsum()
    segments = (
        pd.DataFrame(dict(v5_won=outcome, date=dates))
        .groupby(runs)
        .agg(
            v5_won=("v5_won", "first"),
            start=("date", "min"),
            end=("date", "max"),
            days=("date", "count"),
        )
    )
    segments["both_boundaries_observed"] = (segments.start - DAY).isin(dates) & (
        segments.end + DAY
    ).isin(dates)
    segments.to_csv(here / "runs.csv", index=False)
    noon = noon_results(hours, historical, args.board)
    noon.to_csv(here / "noon.csv", index_label="end_noon", float_format="%.6f")
    if (here / "forward-hours.csv").exists():
        fwd = pd.read_csv(
            here / "forward-hours.csv", index_col="hour", parse_dates=True
        )
        forward = fwd.groupby(fwd.index.normalize()).sum()
        for day in forward.index:
            proof = json.loads((here / "forward" / f"{day.date()}.json").read_bytes())
            for col in ["probability", "base"]:
                forward.loc[day, col] = proof.get(col, np.nan)
        available = forward.dropna(subset=["probability"])
        if len(available):
            subsets["prospective"] = available
            forward.to_csv(
                here / "forward-daily.csv", index_label="delivery", float_format="%.8f"
            )
            noon_results(fwd, available, args.board).to_csv(
                here / "forward-noon.csv", index_label="end_noon", float_format="%.6f"
            )
    pd.DataFrame({name: summarize(rows) for name, rows in subsets.items()}).T.to_csv(
        here / "summary.csv", index_label="sample", float_format="%.6f"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path(__file__).parent)
    parser.add_argument(
        "--board", type=Path, default=Path("/private/tmp/sfh-top3-board")
    )
    report(parser.parse_args())
