"""Test the nine synoptic features at unchanged 20 MW V3 construction on released curves."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from paper_v3_allocation_curves import reclear
from replay_model_combination import V3, load_inputs, strategy_at
from replay_v3_allocation import LEDGER, read_live
from sklearn.base import clone
from threadpoolctl import threadpool_limits

FIT_CUTOFF = pd.Timestamp("2025-03-31 12:00", tz="UTC")
WINDOWS = (
    ("April 12–30", "2025-04-12", "2025-05-01"),
    ("May 1–15", "2025-05-01", "2025-05-16"),
    ("May 16–31", "2025-05-16", "2025-06-01"),
    ("June 1–25", "2025-06-01", "2025-06-26"),
    ("June 26 onward", "2025-06-26", "2099-01-01"),
)
VOLUME = np.full((24, 1), 20.0)


def add_synoptic(base, outlook):
    """Append nine same-day wind, revision and residual-demand features to V3 spread X."""
    day = base.index.normalize()
    revision = base.rev_da_res_1_9.groupby(day)
    residual = base.da_res.groupby(day)
    provider_delta = outlook.wind_forecaster_1 - outlook.wind_forecaster_3
    return base.assign(
        day_rev_res_mean=revision.transform("mean"),
        rev_res_3h_mean=revision.transform(lambda value: value.rolling(3, center=True).mean()),
        rev_res_slope_2h=revision.shift(-1) - revision.shift(1),
        day_wind_eq_minus_da=base.wind_eq_minus_da.groupby(day).transform("mean"),
        day_wind_f1_m_f3=provider_delta.groupby(day).transform("mean"),
        wind_phase_ramp_diff=provider_delta.groupby(day).diff(),
        day_res_range=residual.transform("max") - residual.transform("min"),
        res_ramp_3h_bwd=base.da_res - residual.shift(3),
        res_ramp_3h_fwd=residual.shift(-3) - base.da_res,
    )


def fit(v3, training_panel):
    """Freeze a pinned V3 spread head and its feature-matched synoptic counterpart."""
    frozen = pd.read_parquet(training_panel).sort_index()
    train = frozen[frozen.index < FIT_CUTOFF].dropna(subset=[v3.CLEAR, v3.SETTLE])
    model = v3.fit_settlement(train)
    _, x = v3.build_feature_matrices(train, history_context=train)
    extra = add_synoptic(x, train)
    spread = train[v3.SETTLE] - train[v3.CLEAR]
    ridge = clone(model.spread_ridge).fit(extra, spread)
    tree = clone(model.spread_hgb).fit(extra, spread)
    return model, ridge, tree, len(train)


def gate_frame(v3, history, products, snapshots):
    """Use the stored gate frame when available and apply the pinned V3 lag embargo."""
    day = products[0].normalize()
    path = snapshots / f"hourly-{day.date()}.parquet" if snapshots else None
    if path and path.exists():
        frame = pd.read_parquet(path).sort_index()
        current = frame.reindex(products)
        if current[[v3.CLEAR, v3.SETTLE]].notna().any().any():
            raise ValueError(f"The cached gate contained current market prices for {day.date()}")
        source = "captured gate"
    else:
        frame = history
        current = history.reindex(products)
        source = "reconstructed gate"
    context = frame[frame.index < day].tail(21 * 24).copy()
    prior_gate = day - pd.Timedelta(hours=36)
    outcomes = [v3.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"]
    context.loc[context.index >= prior_gate, outcomes] = np.nan
    return current, context, source


def make_plan(v3, fitted, actual, history, snapshots, start, through):
    """Anchor the paired spread delta to the immutable V3 incumbent limit pair."""
    base, ridge, tree, _ = fitted
    plan = {}
    diagnostics = []
    available = actual.loc[start:through]
    for daystamp, day in available.groupby(available.index.normalize()):
        expected = pd.date_range(daystamp, periods=24, freq="h")
        if not day.index.equals(expected) or not day.complete.all() or day.spread.isna().any():
            continue
        if not (day.v3_sell - day.v3_buy).between(8.999, 9.001).all():
            continue
        products = day.index
        current, context, source = gate_frame(v3, history, products, snapshots)
        _, xs = v3.build_feature_matrices(current, history_context=context)
        xs = xs.reindex(columns=base.spread_columns)
        extra = add_synoptic(xs, current)
        predicted = (base.spread_ridge.predict(xs) + base.spread_hgb.predict(xs)) / 2
        candidate = (ridge.predict(extra) + tree.predict(extra)) / 2
        delta = candidate - predicted
        original = day[["v3_buy", "v3_sell"]].to_numpy().T[:, :, None]
        book = (original + delta[None, :, None]).clip(-500.0, 1200.0).round(4)
        books = {
            20: {
                "V3_native": np.concatenate((original, VOLUME[None])),
                "synoptic9": np.concatenate((book, VOLUME[None])),
            }
        }
        plan.update({hour: (i, books) for i, hour in enumerate(products)})
        diagnostics.extend(
            zip(products, [source] * 24, predicted, candidate, delta, day.spread, strict=True)
        )
    return plan, pd.DataFrame(
        diagnostics,
        columns=["time", "source", "base_spread", "synoptic_spread", "spread_delta", "realised_spread"],
    )


def summarize(results, diagnostics):
    """Return matched cash and worst-day statistics for the frozen fit and actual V3."""
    outcomes = results[results.scenario.eq("observed")]
    counts = outcomes[outcomes.model.eq("official")].time.dt.normalize().value_counts()
    outcomes = outcomes[outcomes.time.dt.normalize().isin(counts[counts.eq(24)].index)]
    rows = []
    periods = [*WINDOWS, ("Combined", "2025-04-12", "2099-01-01")]
    for label, start, end in periods:
        selected = outcomes[(outcomes.time >= start) & (outcomes.time < end)]
        for shock, marks in selected[selected.model.isin(["V3_native", "synoptic9"])].groupby("shock"):
            daily = marks.groupby([marks.time.dt.normalize(), "model"]).pnl.sum().unstack()
            edge = daily.synoptic9 - daily.V3_native
            equity = np.vstack((np.zeros(2), daily.cumsum().to_numpy()))
            drawdowns = (np.maximum.accumulate(equity, axis=0) - equity).max(axis=0)
            rows.append(
                (
                    label,
                    shock,
                    len(daily),
                    daily.V3_native.sum(),
                    daily.synoptic9.sum(),
                    edge.sum(),
                    daily.V3_native.min(),
                    daily.synoptic9.min(),
                    *drawdowns,
                    *(daily < 0).sum(),
                    int((edge > 0).sum()),
                    edge.sum() - edge.nlargest(2).sum(),
                )
            )
        d = diagnostics[diagnostics.time.isin(selected.time)]
        if not d.empty:
            print(
                label,
                "inputs",
                d.source.value_counts().to_dict(),
                "spread corr V3/9",
                d.base_spread.corr(d.realised_spread).round(4),
                d.synoptic_spread.corr(d.realised_spread).round(4),
            )
    print(
        pd.DataFrame(
            rows,
            columns=[
                "period",
                "stress",
                "days",
                "v3",
                "synoptic9",
                "delta",
                "v3_worst",
                "synoptic_worst",
                "v3_drawdown",
                "synoptic_drawdown",
                "v3_loss_days",
                "synoptic_loss_days",
                "days_ahead",
                "delta_ex_top2",
            ],
        )
        .round(2)
        .to_string(index=False)
    )
    parity = outcomes[outcomes.model.isin(["official", "reinsertion"])].pivot(
        index="time", columns="model", values="pnl"
    )
    print(
        "Official / reinsertion EUR",
        parity.sum().round(2).to_dict(),
        "largest hourly difference",
        round((parity.official - parity.reinsertion).abs().max(), 5),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument(
        "--training-panel", type=Path, required=True, help="Frozen training-da-gates.parquet"
    )
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--gate-frames", type=Path, help="Optional thermal gate-inputs directory")
    parser.add_argument("--curves", type=Path, nargs="+", required=True)
    parser.add_argument("--start", default="2025-04-12")
    parser.add_argument("--through", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    v3 = strategy_at(V3)
    actual, raw = read_live(args.ledger)
    history, _, _ = load_inputs(v3, args.archive, args.ledger)
    with threadpool_limits(limits=1):
        frozen = fit(v3, args.training_panel)
        print(f"Frozen at {FIT_CUTOFF}, trained {frozen[-1]} hourly labels", flush=True)
        plan, diagnostics = make_plan(
            v3, frozen, actual, history, args.gate_frames, args.start, args.through
        )
    result = reclear(actual, raw, plan, args.curves, shocks=(0, 5, 15))
    result = result[result.scenario.eq("observed")].merge(
        diagnostics, on="time", how="left", validate="many_to_one"
    )
    if args.output:
        result.to_parquet(args.output, index=False)
    summarize(result, diagnostics)


if __name__ == "__main__":
    main()
