"""Test whether yesterday's weather-adjusted settlement residual can improve today's V3 quotes."""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from phase_depth import physical_marks
from replay_bid_size import benchmark_hours, cash


def check(state, curves, start, stop, law, errors, clear_book, remove_team):
    """Move V3 limits by half the last released residual or raw spread at the same 20 MW size."""
    ledger = state / "ledger.sqlite3"
    marks = physical_marks(ledger, start - pd.Timedelta(days=2), stop, law, errors)
    marks["spread"] = marks.settlement - marks.day_ahead
    rows = []
    for hour, grid, bid, ask, buy, sell in benchmark_hours(
        ledger, state / "trials", curves, start, stop, remove_team
    ):
        gate = hour.normalize() - pd.Timedelta(hours=12)
        prev = marks.reindex(pd.date_range(end=gate, periods=25, freq="h")[:-1])
        if len(prev) != 24 or prev[["spread", "physical_residual"]].isna().any().any():
            raise ValueError(f"Missing released history before {gate}")
        for policy, margin in (
            ("V3", 0.0),
            ("released_spread", prev.spread.mean()),
            ("physical_residual", prev.physical_residual.mean()),
        ):
            shift = float(np.clip(0.5 * margin, -8, 8))
            bl, sl = round(bid + shift, 4), round(ask + shift, 4)
            qty, pnl, stressed = cash(
                grid,
                min(1200, bl),
                max(-500, sl),
                20 * (bl >= -500),
                20 * (sl <= 1200),
                buy,
                sell,
                clear_book,
            )
            rows.append(
                (
                    hour,
                    policy,
                    margin,
                    shift,
                    qty,
                    pnl,
                    stressed,
                    marks.at[hour, "physical_residual"],
                )
            )
    return pd.DataFrame(
        rows,
        columns=[
            "hour",
            "policy",
            "prior",
            "shift",
            "filled",
            "pnl",
            "stressed",
            "residual",
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("thermal_source", type=Path)
    p.add_argument("curves", type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument(
        "--state", type=Path, default=Path.home() / ".local/state/sfhackathon/live"
    )
    a = p.parse_args()
    sys.path.insert(0, str(a.thermal_source / "research/methods/thermal_gate"))
    from auction import clear_book, remove_team
    from frozen import load_model
    from physical import error

    x = check(
        a.state,
        a.curves,
        a.start.date(),
        a.stop.date(),
        load_model("physical.pkl")[0],
        error,
        clear_book,
        remove_team,
    )
    g = x.groupby("policy")
    total = g[["pnl", "stressed", "filled"]].sum()
    d = x.groupby([x.hour.dt.date, "policy"]).pnl.sum().unstack()
    lift = d.sub(d.V3, axis=0)
    total["worst_day"] = d.min()
    total["gain_ex_best_two"] = lift.sum() - lift.apply(lambda z: z.nlargest(2).sum())
    residual = (
        x[x.policy == "physical_residual"]
        .groupby(x.hour.dt.date)
        .agg(prior=("prior", "first"), target=("residual", "mean"))
    )
    print(
        "Gate prior versus next delivery daily residual correlation",
        residual.prior.corr(residual.target),
    )
    print(total.round(2).to_string())
