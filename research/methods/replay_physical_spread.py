"""Offline 1 MW price-taking comparison of V3 and physical-only spread challengers.

Run the standalone comparison with the V3 strategy in commit be5b80e.
"""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import HuberRegressor

from sfhackathon import strategy as s

ACTUALS = {"load": "demand_mw", "solar": "solar_mw", "wind": "wind_mw", "thermal": "thermal_available_mw"}
HOUR = pd.Timedelta(hours=1)
DAY = pd.Timedelta(days=1)


def physical_features(frame, context):
    """Replace price lags in the spread branch with released forecast errors in MW."""
    _, features = s.build_feature_matrices(frame, context)
    drop = [name for name in features if "spread" in name or name == "same_h_lag"
            or name.startswith(("dm1_morn_", "roll7_"))]
    features = features.drop(columns=drop)
    days = context.index.normalize()
    previous = frame.index.normalize() - DAY
    completed = previous - DAY
    errors = {}
    for tech, actual in ACTUALS.items():
        forecast = context.thermal_announced_mw if tech == "thermal" else s._da_weighted(context, tech)[0]
        error = context[actual] - forecast
        daily = error.groupby(days).mean()
        morning = error[context.index.hour < 12]
        errors[f"dm1_morn_{tech}_err"] = morning.groupby(morning.index.normalize()).mean().reindex(previous)
        errors[f"dm2_{tech}_err"] = daily.reindex(completed)
        for n in (7, 14, 30):
            errors[f"roll{n}_{tech}_err"] = daily.rolling(f"{n}D", min_periods=2).mean().reindex(completed)
        if tech != "thermal":
            for provider in s._provider_columns(context, tech):
                bias = (context[actual] - context[provider]).groupby(days).mean()
                errors[f"roll30_err_{provider}"] = bias.rolling("30D", min_periods=2).mean().reindex(completed)
    return features.assign(**{name: values.to_numpy() for name, values in errors.items()})


def structural_spread(model, frame, context, features, raw_da):
    """Reprice the DA model after adding the preceding 30-day mean physical forecast errors."""
    adjusted = frame.copy()
    for tech in ACTUALS:
        bias = features[f"roll30_{tech}_err"].fillna(0)
        columns = ["thermal_announced_mw"] if tech == "thermal" else s._provider_columns(frame, tech)
        for col in columns:
            adjusted[col] = (adjusted[col] + bias).clip(lower=0)
    da_features, _ = s.build_feature_matrices(adjusted, context)
    return model.da_ridge.predict(da_features) + model.da_hgb.predict(da_features) - raw_da


def compare(train, future, context):
    """Fit each candidate on the same pre-gate labels and predict hourly spread in EUR/MWh."""
    model = s.fit_settlement(train)
    da, baseline, _ = s.predict_components(model, future, history_context=context)
    train_x, future_x = physical_features(train, train), physical_features(future, context)
    future_x = future_x.reindex(columns=train_x.columns)
    y = train[s.SETTLE] - train[s.CLEAR]
    train_da = s.predict_components(model, train, history_context=train)[0]
    structure_train = structural_spread(model, train, train, train_x, train_da)
    structure_future = structural_spread(model, future, context, future_x, da)
    output = pd.DataFrame({"da": da, "V3": baseline}, index=future.index)
    for name in ("physical", "robust", "structural"):
        target = y - structure_train if name == "structural" else y
        linear = clone(model.spread_ridge)
        if name != "physical":
            linear.steps[-1] = ("huber", HuberRegressor(alpha=0.01, epsilon=1.35, max_iter=300))
        linear.fit(train_x, target)
        tree = clone(model.spread_hgb).fit(train_x, target if name == "physical" else target.clip(-120, 120))
        output[name] = 0.5 * (linear.predict(future_x) + tree.predict(future_x))
        if name == "structural":
            output[name] += structure_future
    return output


def with_live(archive, commodities, ledger, strategy):
    """Overlay released ledger outcomes and cached inputs using the replay's strategy module."""
    with closing(sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        markets = db.execute("""
            SELECT delivery_utc, day_ahead, settlement, outlook_json, demand_mw, wind_mw, solar_mw, thermal_available_mw
            FROM live_market WHERE voided_by IS NULL AND day_ahead IS NOT NULL AND realised_available = 1
        """).fetchall()
        quotes = pd.read_sql_query("""
            SELECT delivery_date, commodity, price FROM live_commodities
            WHERE julianday(trade_date) <= julianday(delivery_date, '-12 hours')
        """, db)
        revisions = db.execute("SELECT delivery_utc, rev_json FROM live_revisions").fetchall()
    if not markets:
        return archive
    live = strategy.indexed(pd.DataFrame([
        {**json.loads(outlook), "delivery_utc": ts, strategy.CLEAR: da, strategy.SETTLE: settle, "demand_mw": load,
         "wind_mw": wind, "solar_mw": solar, "thermal_available_mw": thermal}
        for ts, da, settle, outlook, load, wind, solar, thermal in markets
    ]))
    if not quotes.empty:
        quotes["delivery_date"] = pd.to_datetime(quotes.delivery_date, utc=True)
        commodities = quotes.pivot(index="delivery_date", columns="commodity", values="price").combine_first(commodities)
    rev = strategy.indexed(pd.DataFrame([{**json.loads(row), "delivery_utc": ts} for ts, row in revisions])) if revisions else None
    merged = pd.concat([archive, strategy.attach_revisions(strategy.attach_commodities(live, commodities), rev)])
    return merged.loc[~merged.index.duplicated(keep="last")].sort_index()


def scores(predictions, context, beta, margin, market_weight):
    """Return quarterly cash P&L at fixed market prices and €5/€15 adverse execution stresses."""
    ix = predictions.index
    market = context[s.SETTLE] - context[s.CLEAR]
    last_day = market.rolling("24h", min_periods=24).mean().reindex(ix.normalize() - 13 * HOUR).to_numpy()
    cap = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
               max_buy_mw_per_product=1., max_sell_mw_per_product=1.)
    totals = []
    for name in predictions.columns.drop("da"):
        spread = predictions[name].to_numpy()
        spread = np.where(np.isfinite(last_day), (1 - market_weight) * spread + market_weight * last_day, spread)
        book = s.build_ladder_orders({"products": ix, "order_constraints": cap},
                                     predictions.da + spread / (1 - beta), buffer=margin / (1 - beta))
        clearing = context[s.CLEAR].reindex(ix)
        hourly = {}
        for shift in (0, 5, 15):
            if not shift:
                fill, _ = s._replay_fills(book, clearing)
            else:
                fills = []
                for side, direction in (("buy", 1), ("sell", -1)):
                    orders = [o for o in book if o.side == side]
                    signed, _ = s._replay_fills(orders, clearing + direction * shift)
                    fills.append(signed)
                fill = fills[0] + fills[1]
            hourly[shift] = fill * market.reindex(ix) - shift * fill.abs()
        table = pd.DataFrame(hourly).dropna()
        groups = table.index.tz_localize(None).to_period("Q").astype(str).to_numpy(dtype=object)
        live = table.index.year >= 2025
        groups[live] = np.select([table.index[live] < "2025-01-25", table.index[live] < "2025-01-29",
                                  table.index[live] < "2025-02-01"], ["Jan 1-24", "Jan 25-28", "Jan 29-31"],
                                 default="February")
        totals.append(table.groupby(groups).sum().assign(model=name))
    return pd.concat(totals).rename(columns={0: "cash", 5: "stress5", 15: "stress15"}).round(0)


def main():
    """Replay frozen 2023, optional July-refit, and opening-2025 models against local data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--july-refit", action="store_true")
    parser.add_argument("--end", default="2025-02-08", help="Exclusive UTC delivery date")
    parser.add_argument("--beta", type=float, default=0.5)
    parser.add_argument("--margin", type=float, default=4)
    parser.add_argument("--market-weight", type=float, default=0.25)
    args = parser.parse_args()
    archive = s.indexed(pd.read_parquet(args.archive / "prices_hourly"))
    commodities = s.load_commodities(args.archive)
    cached = args.archive / "revisions_hourly_v3.parquet"
    revisions = pd.read_parquet(cached) if cached.exists() else s.compute_revisions_from_rows(pd.read_parquet(args.archive / "forecasts"))
    archive = s.attach_revisions(s.attach_commodities(archive, commodities), revisions)
    combined = with_live(archive, commodities, args.ledger, s) if args.ledger else archive
    folds = [("2024-01-01", "2025-01-01", archive)]
    if args.july_refit:
        folds = [("2024-01-01", "2024-07-01", archive), ("2024-07-01", "2025-01-01", archive)]
    if args.ledger:
        folds.append(("2025-01-01", args.end, combined))
    for start, end, context in folds:
        gate = pd.Timestamp(start, tz="UTC") - 12 * HOUR
        train = archive.loc[archive.index + HOUR <= gate].dropna(subset=[s.SETTLE, s.CLEAR])
        future = context.loc[(context.index >= start) & (context.index < end)]
        if context is combined and start >= "2025":
            future = future.loc[future.groupby(future.index.normalize())[s.SETTLE].transform("count") == 24]
        if not future.empty:
            print(f"Fit through {gate}, scoring {future.index.min()} to {future.index.max()}", flush=True)
            print(scores(compare(train, future, context), context, args.beta, args.margin, args.market_weight))


if __name__ == "__main__":
    main()
