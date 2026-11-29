"""Summarize complete delivery days, morning short losses and net cash on matched public windows."""

import argparse
from pathlib import Path
import pandas as pd

from score import DAY, LEADERS, TEAM, standings


def summarize(path, board):
    """Aggregate independent policy performances plus ex-post diagnostics and official rank gaps."""
    data = pd.read_csv(path, index_col="hour", parse_dates=True)
    day = data.index.normalize()
    for policy in ["conditional", "unconditional"]:
        data[policy + "_changed"] = (data[policy + "_net"] - data.v3_net).abs()
    cols = [
        "actual",
        "v3",
        "conditional",
        "unconditional",
        "conditional_changed",
        "unconditional_changed",
    ]
    daily = data[cols].groupby(day).sum()
    daily.to_csv(
        path.with_suffix(".daily.csv"), index_label="delivery", float_format="%.6f"
    )
    samples = [("all", data)] + list(data.groupby(data.index.strftime("%Y-%m")))
    if path.stem == "historical":
        samples.append(("latest historical", data.loc["2026-01-17":"2026-02-16"]))
    rows = []
    for sample, frame in samples:
        groups = frame.groupby(frame.index.normalize())[cols].sum()
        for policy, move in [
            ("conditional", "conditional_move"),
            ("unconditional", "always_move"),
        ]:
            gross = groups[policy] - groups.v3
            turnover = groups[policy + "_changed"]
            stress = gross - 5 * turnover
            rows.append(
                dict(
                    sample=sample,
                    policy=policy,
                    days=len(groups),
                    native=groups.v3.sum(),
                    cash=groups[policy].sum(),
                    quotes=frame[move].sum(),
                    changed_mwh=turnover.sum(),
                    changed_hours=frame[policy + "_changed"].gt(0.00001).sum(),
                    lift=gross.sum(),
                    ex2=gross.sum() - gross.nlargest(2).sum(),
                    stress5=stress.sum(),
                    stress5_ex2=stress.sum() - stress.nlargest(2).sum(),
                    win_days=gross.gt(0.01).sum(),
                )
            )
    pd.DataFrame(rows).to_csv(
        path.with_suffix(".summary.csv"), index=False, float_format="%.6f"
    )
    morning = data[data.local_hour.between(6, 9)]
    premium = morning.settle - morning.v3_clear
    short = morning.v3_net < 0
    masks = {
        "all morning": morning.index == morning.index,
        "short + positive premium": short & premium.gt(0),
        "short + premium above EUR10": short & premium.gt(10),
        "short + top-decile morning settlement": short
        & morning.settle.ge(morning.settle.quantile(0.9)),
    }
    overlaps = []
    for desc, mask in masks.items():
        frame = morning[mask]
        overlaps.append(
            dict(
                condition=desc,
                hours=len(frame),
                v3=frame.v3.sum(),
                conditional_lift=(frame.conditional - frame.v3).sum(),
                unconditional_lift=(frame.unconditional - frame.v3).sum(),
                conditional_net_change=frame.conditional_changed.sum(),
                unconditional_net_change=frame.unconditional_changed.sum(),
                conditional_buy_moves=frame.conditional_move.sum(),
                unconditional_buy_moves=frame.always_move.sum(),
            )
        )
    pd.DataFrame(overlaps).to_csv(
        path.with_suffix(".shorts.csv"), index=False, float_format="%.6f"
    )
    groups = data.groupby((data.index - DAY / 2).floor("D") + 1.5 * DAY)
    windows = groups[cols].sum().loc[groups.size().eq(24)]
    lifts = (
        windows[["actual", "conditional", "unconditional"]]
        .sub(windows.actual, axis=0)
        .cumsum()
    )
    for cut in windows.index:
        after, sha1 = standings(board, cut)
        before, sha0 = standings(board, cut - DAY)
        delta = after - before
        if abs(delta[TEAM] - windows.loc[cut, "actual"]) > 3:
            raise ValueError(f"Official noon mismatch {cut}")
        for name in LEADERS + [TEAM]:
            windows.loc[cut, name] = delta[name]
        windows.loc[cut, "actual_gap_to_third"] = (
            after.drop(TEAM).nlargest(3).iloc[-1] - after[TEAM]
        )
        for policy in lifts.columns:
            windows.loc[cut, policy + "_rank"] = (
                1 + after.drop(TEAM).gt(after[TEAM] + lifts.loc[cut, policy]).sum()
            )
        windows.loc[cut, "start_sha256"] = sha0
        windows.loc[cut, "end_sha256"] = sha1
    for policy in ["conditional", "unconditional"]:
        windows[policy + "_gap_to_third"] = (
            windows.actual_gap_to_third - (windows[policy] - windows.actual).cumsum()
        )
    windows.to_csv(
        path.with_suffix(".noon.csv"), index_label="end_noon", float_format="%.6f"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument(
        "--board", type=Path, default=Path("/private/tmp/sfh-top3-board")
    )
    args = parser.parse_args()
    for path in args.files:
        summarize(path, args.board)
