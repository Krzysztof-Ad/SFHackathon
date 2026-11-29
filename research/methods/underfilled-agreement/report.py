"""Summarize the hourly agreement experiment across delivery days and matched public noon windows."""

import argparse
import json
from pathlib import Path

import pandas as pd

from agreement import DAY, sha

LEADERS = ["aLLMighty aLLMonds", "gex", "Els Quantre Fantàstics"]
TEAM = "2Good2BeTrue"


def summary(name, hours):
    """Report cash, stress, drawdown and best-two-day concentration for each complete calendar subset."""
    date = hours.index.normalize()
    day = hours.groupby(date).sum()
    info = dict(
        sample=name,
        days=len(day),
        hours=len(hours),
        buy_moves=hours.direction.gt(0).sum(),
        sell_moves=hours.direction.lt(0).sum(),
        fill_changes=hours.changed.gt(0.00001).sum(),
        changed_mwh=hours.changed.sum(),
        v3=hours.v3.sum(),
        candidate=hours.one_rung.sum(),
        v5=hours.v5.sum(),
    )
    for variant in ["one_rung", "v5"]:
        changed = day.changed if variant == "one_rung" else day.v5_changed
        for cost in (0, 5, 15):
            lift = day[variant] - day.v3 - cost * changed
            info[f"{variant}_lift_{cost}"] = lift.sum()
            info[f"{variant}_lift_{cost}_ex2"] = lift.sum() - lift.nlargest(2).sum()
    for variant in ["one_rung", "v3", "v5"]:
        cumulative = day[variant].cumsum()
        info[f"{variant}_drawdown"] = (
            cumulative.cummax().clip(lower=0) - cumulative
        ).max()
    return info


def standings(board, date):
    """Read the official scores at the specified simulated noon cutoff."""
    raw = (board / f"{date.date()}.json").read_bytes()
    data = json.loads(raw)
    if (
        pd.Timestamp(data["as_of_simulated_at"]) != date
        or data["history_revision"] != 0
        or data["frozen_at"] is not None
        or len(data["entries"]) != 21
    ):
        raise ValueError(f"Invalid scoreboard {date}")
    levels = pd.Series(
        {row["team_name"]: row["released_pnl_eur"] for row in data["entries"]}
    )
    return levels, sha(raw)


def peer_windows(data, board):
    """Reconcile actual hourly cash and calculate the field gaps on identical complete noon intervals."""
    groups = data.groupby((data.index - DAY / 2).floor("D") + 1.5 * DAY)
    output = (
        groups[["one_rung", "v3", "v5", "actual", "changed", "v5_changed"]]
        .sum()
        .loc[groups.size().eq(24)]
    )
    if output.empty:
        return output
    for cut in output.index:
        current, end_sha = standings(board, cut)
        prior, start_sha = standings(board, cut - DAY)
        delta = current - prior
        output.loc[cut, "start_board_sha256"] = start_sha
        output.loc[cut, "end_board_sha256"] = end_sha
        for name in LEADERS + [TEAM]:
            output.loc[cut, name] = delta[name]
        peers = current.drop(labels=TEAM).nlargest(3)
        output.loc[cut, "official_gap_to_third"] = peers.iloc[-1] - current[TEAM]
        if abs(delta[TEAM] - output.loc[cut, "actual"]) > 3:
            raise ValueError(f"Scoreboard reconciliation exceeded €3 on {cut}")
    output["cash_lift_vs_actual"] = output.one_rung - output.actual
    # Alter only the observed hourly choices and hold all rivals' official cash fixed.
    output["candidate_gap_to_third"] = (
        output.official_gap_to_third - output.cash_lift_vs_actual.cumsum()
    )
    return output


def report(path, board):
    """Write monthly and held-out scorecards, daily returns and reconciled rival comparisons."""
    data = pd.read_csv(path, parse_dates=["hour"]).set_index("hour")
    data["changed"] = (data.one_rung_net - data.v3_net).abs()
    data["v5_changed"] = (data.v5_net - data.v3_net).abs()
    metrics = [summary("all", data)]
    daily = data.groupby(data.index.normalize())[
        ["v3", "one_rung", "v5", "actual", "changed", "v5_changed"]
    ].sum()
    daily["moved_hours"] = data.direction.ne(0).groupby(data.index.normalize()).sum()
    daily["fill_change_hours"] = (
        data.changed.gt(0.00001).groupby(data.index.normalize()).sum()
    )
    daily.to_csv(
        path.with_suffix(".daily.csv"), index_label="delivery", float_format="%.8f"
    )
    for month, frame in data.groupby(data.index.strftime("%Y-%m")):
        metrics.append(summary(month, frame))
    if path.stem == "historical":
        metrics.append(
            summary("latest historical", data.loc["2026-01-17":"2026-02-16"])
        )
    pd.DataFrame(metrics).to_csv(
        path.with_suffix(".summary.csv"), index=False, float_format="%.6f"
    )
    peer_windows(data, board).to_csv(
        path.with_suffix(".noon.csv"), index_label="cutoff", float_format="%.8f"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument(
        "--board", type=Path, default=Path("/private/tmp/sfh-top3-board")
    )
    a = parser.parse_args()
    for path in a.files:
        report(path, a.board)
