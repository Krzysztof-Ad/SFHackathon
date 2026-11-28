"""Re-clear 60 MW V3 ladders against coherent rival-flow shocks on earlier single-row auctions."""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from replay_bid_size import benchmark_hours


def replay(ledger, trials, curves, start, stop, remove_team, clear_many):
    """Return matched hourly cash for fixed competitor flows in MW and three own-book policies."""
    records = []
    fractions = np.linspace(0.0, 1.0, 10) ** 1.35
    for hour, grid, bid, ask, buy, sell in benchmark_hours(
        ledger, trials, curves, start, stop, remove_team
    ):
        prices, supply, demand = grid
        center = (bid + ask) / 2
        # The one-row book normally has a symmetric EUR 4.5/MWh half-width.
        if not np.isclose(ask - bid, 9.0, atol=0.00011):
            raise ValueError(
                f"V3 center cannot be recovered from these limits at {hour}"
            )
        actual_net = buy.filled_mw - sell.filled_mw
        for label, size, span in (
            ("native60", 60, 30.5),
            ("native30", 30, 30.5),
            ("tighter60", 60, 14),
        ):
            offsets = 4.5 + span * fractions
            bids = (center - offsets).round(4)
            asks = (center + offsets).round(4)
            sizes = np.full(10, size / 10)
            b, s = bids >= -500, asks <= 1200
            base = clear_many(*grid, bids[b], sizes[b], asks[s], sizes[s])
            for flow in (-600, -240, 0, 240, 600):
                # A rival buy is marketable across the published support. A rival sell adds supply.
                p, bf, sf = clear_many(
                    prices,
                    supply + max(0, -flow),
                    demand + max(0, flow),
                    bids[b],
                    sizes[b],
                    asks[s],
                    sizes[s],
                )
                if not prices[0] < p < prices[-1]:
                    raise ValueError(f"Marketable-flow assumption failed at {hour}")
                net = bf - sf
                gross = net * (buy.realised_price_eur_mwh - p)
                cash = gross - 0.0187 * net * (flow + net - actual_net)
                records.append((hour, label, flow, p - base[0], bf, sf, gross, cash))
    return pd.DataFrame(
        records,
        columns=[
            "hour",
            "policy",
            "rival_net_mw",
            "clearing_change",
            "buy_mwh",
            "sell_mwh",
            "fixed_settlement_eur",
            "stressed_eur",
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "thermal_source", type=Path, help="Checkout of research/thermal-gate-physical"
    )
    p.add_argument(
        "allocation_source",
        type=Path,
        help="Checkout of research/v3-auction-allocation",
    )
    p.add_argument("curves", type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument(
        "--state", type=Path, default=Path.home() / ".local/state/sfhackathon/live"
    )
    args = p.parse_args()
    sys.path[:0] = [
        str(args.thermal_source / "research/methods/thermal_gate"),
        str(args.allocation_source / "research/methods"),
    ]
    from auction import remove_team
    from replay_v3_allocation_curves import clear_many

    x = replay(
        args.state / "ledger.sqlite3",
        args.state / "trials",
        args.curves,
        args.start.date(),
        args.stop.date(),
        remove_team,
        clear_many,
    )
    grouped = x.groupby(["policy", "rival_net_mw"])
    result = grouped[
        ["buy_mwh", "sell_mwh", "fixed_settlement_eur", "stressed_eur"]
    ].sum()
    result["median_abs_clearing_change"] = grouped.clearing_change.apply(
        lambda v: v.abs().median()
    )
    result["p90_abs_clearing_change"] = grouped.clearing_change.apply(
        lambda v: v.abs().quantile(0.9)
    )
    result["worst_day_stressed"] = (
        x.groupby(["policy", "rival_net_mw", x.hour.dt.date])
        .stressed_eur.sum()
        .groupby(level=[0, 1])
        .min()
    )
    print(result.round(2).to_string())
