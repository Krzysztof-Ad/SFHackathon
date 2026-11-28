"""Evaluate two prespecified forecast gates on matched V3 and thermal curve-insertion scores."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation import LEDGER
from v3_allocation_ladders import gate_utilization, live_outlook

MODELS = ("v3", "physical", "thermal")
PERIODS = (
    ("April reconstruction", "2025-04-12", "2025-05-01"),
    ("May reconstruction", "2025-05-01", "2025-05-11"),
    ("May frozen", "2025-05-16", "2025-06-01"),
    ("June frozen", "2025-06-01", "2025-06-10"),
)


def prompt(directory):
    """Return latest exact-maturity market fuel and carbon quote known before each gate."""
    records = []
    for path in sorted(directory.glob("quotes-*.parquet")):
        rows = pd.read_parquet(path)
        rows["priority"] = path.name.startswith("quotes-gate-")
        records.append(rows)
    if not records:
        raise ValueError(f"No fuel quote snapshots in {directory}")
    quotes = pd.concat(records, ignore_index=True)
    for column in ("trade_date", "delivery_date"):
        quotes[column] = pd.to_datetime(quotes[column], utc=True, format="mixed")
    quotes = quotes[quotes.trade_date <= quotes.delivery_date - pd.Timedelta(hours=12)]
    latest = quotes.sort_values(["trade_date", "priority"]).drop_duplicates(
        ["delivery_date", "commodity"], keep="last"
    )
    return latest.pivot(index="delivery_date", columns="commodity", values="price")


def features(hours, outlook, quotes):
    """Build gate-only utilization, prompt fuel premium and relative announced availability."""
    current = outlook.reindex(hours)
    gate = pd.DataFrame(index=hours)
    gate["utilization"] = gate_utilization(current)
    fuels = quotes.reindex(hours.normalize()).set_axis(hours)
    gate["gas_premium"] = 1.69 * fuels.gas + 0.33 * fuels.co2 - (fuels.coal / 0.38 + 0.90 * fuels.co2)
    availability = outlook.thermal_announced_mw
    reference = np.column_stack(
        [availability.reindex(hours - pd.Timedelta(days=age)).to_numpy() for age in range(1, 8)]
    )
    gate["thermal_relative"] = current.thermal_announced_mw / np.nanmedian(reference, axis=1)
    return gate


def flags(utilization, gas_premium):
    """Switch only on either of the two declared liquidity and fuel-merit conditions."""
    return {
        "plateau": utilization.between(0.21, 0.36, inclusive="left")
        | utilization.between(0.45, 0.53, inclusive="left"),
        "coal_to_gas": utilization.between(0.36, 0.45, inclusive="left") & gas_premium.gt(0),
    }


def exact_scores(paths):
    """Read previously matched exact curve outputs and keep fully paired UTC delivery days."""
    source = pd.concat([pd.read_parquet(path) for path in paths], ignore_index=True)
    scores = source[(source.method == "curves") & source.name.isin(MODELS)].copy()
    scores["t"] = pd.to_datetime(scores.t, utc=True)
    scores = scores.pivot(index="t", columns="name", values=["pnl", "mwh", "da2", "da", "sp"])
    scores = scores.dropna(subset=[("pnl", name) for name in MODELS])
    counts = scores.groupby(scores.index.normalize()).size()
    return scores.loc[scores.index.normalize().isin(counts[counts == 24].index)]


def stats(cash, baseline, activated):
    """Return cash, paired lift, loss tails, and paired lift without two largest gain days."""
    daily = cash.groupby(cash.index.normalize()).sum()
    edge = daily - baseline.groupby(baseline.index.normalize()).sum()
    equity = np.r_[0.0, daily.cumsum()]
    return (
        int(activated.sum()),
        float(cash.sum()),
        float(edge.sum()),
        float(daily.min()),
        float((np.maximum.accumulate(equity) - equity).max()),
        int((edge > 0).sum()),
        float(edge.sum() - edge.nlargest(2).sum()),
    )


def policies(scores, gate):
    """Return paired metrics for native V3, either complete model and the two switches."""
    rows = []
    for window, start, stop in PERIODS:
        data = scores[(scores.index >= start) & (scores.index < stop)]
        if data.empty:
            continue
        g = gate.reindex(data.index)
        rules = flags(g.utilization, g.gas_premium)
        all_hours = pd.Series(True, index=data.index)
        for stress in (0, 5, 15):
            cash = data.pnl - stress * data.mwh
            base = cash.v3
            rows.append((window, len(data), "v3", "always", stress, *stats(base, base, all_hours)))
            for name in ("physical", "thermal"):
                for rule, switched in {"always": all_hours, **rules}.items():
                    pnl = cash[name].where(switched, base)
                    rows.append((window, len(data), name, rule, stress, *stats(pnl, base, switched)))
    return pd.DataFrame(
        rows,
        columns=[
            "window",
            "hours",
            "challenger",
            "rule",
            "stress",
            "active_h",
            "pnl",
            "delta",
            "worst_day",
            "drawdown",
            "days_ahead",
            "delta_ex_top2",
        ],
    )


def attribution(scores, gate):
    """Group paired cash by gate regimes and show observed DA and settlement spread as diagnostics."""
    g = gate.reindex(scores.index).copy()
    g["plateau_regime"] = pd.cut(
        g.utilization,
        [-np.inf, 0.21, 0.36, 0.45, 0.53, np.inf],
        labels=["low cliff", "coal plateau", "coal-gas cliff", "gas plateau", "scarce"],
        right=False,
    )
    g["availability"] = pd.cut(
        g.thermal_relative,
        [-np.inf, 0.98, 1.02, np.inf],
        labels=["lower", "near normal", "higher"],
        right=False,
    )
    g["predicted_da"] = pd.cut(scores.da2.v3, [-np.inf, 40, 70, np.inf], right=False)
    g["observed_da"] = scores.da.v3
    g["observed_spread"] = scores.sp.v3
    g["physical_delta"] = scores.pnl.physical - scores.pnl.v3
    g["thermal_delta"] = scores.pnl.thermal - scores.pnl.v3
    tables = []
    for window, start, stop in PERIODS:
        f = g[(g.index >= start) & (g.index < stop)]
        for feature in ("plateau_regime", "availability", "predicted_da"):
            x = f.groupby(feature, observed=True).agg(
                hours=("observed_da", "size"),
                median_da=("observed_da", "median"),
                spread=("observed_spread", "mean"),
                physical_delta=("physical_delta", "sum"),
                thermal_delta=("thermal_delta", "sum"),
            )
            tables.append(x.reset_index(names="regime").assign(window=window, feature=feature))
    return pd.concat(tables, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scores",
        type=Path,
        nargs="+",
        required=True,
        help="Retrospective and predeadline scores from thermal_gate/score.py at equal submitted MW",
    )
    parser.add_argument("--quotes", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--outlook", type=Path, help="Optional frozen Parquet of gate outlooks")
    args = parser.parse_args()
    scores = exact_scores(args.scores)
    outlook = pd.read_parquet(args.outlook) if args.outlook else live_outlook(args.ledger)
    gates = features(scores.index, outlook, prompt(args.quotes))
    print(policies(scores, gates).round(2).to_string(index=False))
    print(attribution(scores, gates).round(2).to_string(index=False))
    for window, start, stop in PERIODS:
        data = gates[(gates.index >= start) & (gates.index < stop)]
        if not data.empty:
            print(
                window,
                "gas premium min/max",
                round(data.gas_premium.min(), 2),
                round(data.gas_premium.max(), 2),
                "transition hours",
                int(data.utilization.between(0.36, 0.45, inclusive="left").sum()),
            )
    print("Gate coverage", gates.notna().sum().to_dict(), "of", len(gates))


if __name__ == "__main__":
    main()
