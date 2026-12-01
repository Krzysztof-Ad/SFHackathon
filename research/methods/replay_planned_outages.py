"""Compare 2024 V3 conditional quotes with and without a planned-outage extension feature.

Run with the V3 strategy in commit be5b80e.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone

from sfhackathon import strategy as s

HOUR = pd.Timedelta(hours=1)
GATE = pd.Timestamp("2023-12-31 12:00", tz="UTC")
SHIFTS = (0., 5., 15.)
CAPS = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
            max_buy_mw_per_product=1., max_sell_mw_per_product=1.)


def extension_features(notices, history):
    """Estimate unannounced offline MW at each gate using matured 2023 events and a simple prior."""
    notices = notices.sort_values(["event_id", "version"])
    first = notices.groupby("event_id").first()
    planned = first.index[first.start_utc - first.published_utc >= pd.Timedelta(days=7)]
    dates = first.loc[planned, "end_utc"]
    original = dates[(dates.dt.year == 2023) & (dates <= GATE - pd.Timedelta(days=7))]
    known_ends = notices.loc[notices.published_utc <= GATE].groupby("event_id").end_utc.last()
    extension_hours = ((known_ends.reindex(original.index) - original) / HOUR).to_numpy()
    print(f"Matured 2023 planned events {len(original)}")
    for h in (0, 6, 12, 24, 48):
        print(f"  extension beyond {h:2d}h: {np.mean(extension_hours > h):.1%}")

    features = pd.DataFrame(0., index=history.index, columns=["survival", "simple"])
    for _, day in history.groupby("delivery_day"):
        gate = day.gate_utc.iloc[0]
        latest = notices.loc[notices.published_utc <= gate].groupby("event_id", sort=False).last()
        quarters = day.index.repeat(4) + pd.to_timedelta(np.tile([7.5, 22.5, 37.5, 52.5], len(day)), unit="min")
        candidates = latest.loc[latest.index.isin(planned) & latest.version.eq(1)
                                & latest.end_utc.between(quarters.min() - 72 * HOUR, quarters.max())]
        for unit, events in candidates.groupby("unit_id"):
            announced = latest.loc[latest.unit_id.eq(unit)]
            offline = np.zeros(len(quarters), dtype=bool)
            for row in announced.itertuples():
                offline |= (quarters >= row.start_utc) & (quarters < row.end_utc)
            survival = np.zeros(len(quarters))
            simple = np.zeros(len(quarters))
            for row in events.itertuples():
                age = np.asarray((quarters - row.end_utc) / HOUR)
                active = (age >= 0) & (age < 72) & ~offline
                risk = (extension_hours[:, None] > age[active]).mean(axis=0)
                survival[active] = np.maximum(survival[active], row.unavailable_mw * risk)
                within_12h = active & (age < 12)
                simple[within_12h] = np.maximum(simple[within_12h], row.unavailable_mw * 0.73)
            features.loc[day.index, "survival"] += survival.reshape(-1, 4).mean(axis=1)
            features.loc[day.index, "simple"] += simple.reshape(-1, 4).mean(axis=1)
    return features


def cash(da, spread, future, history):
    """Replay first-rung 1 MW quotes at fixed clearing and settlement with adverse entry shifts."""
    # The last included product starts at 11:00 UTC on D-1. Reindex first to preserve missing hours.
    actual = history[s.SETTLE] - history[s.CLEAR]
    hourly = actual.reindex(pd.date_range(actual.index.min(), actual.index.max(), freq="h"))
    recent = hourly.rolling(24, min_periods=24).mean().reindex(future.index.normalize() - 13 * HOUR).to_numpy()
    spread = np.where(np.isfinite(recent), 0.75 * spread + 0.25 * recent, spread)
    # The selected beta is 0.5, so its €4 expected-edge margin maps to €8 limit distance.
    orders = s.build_ladder_orders({"products": future.index, "order_constraints": CAPS},
                                   da + 2 * spread, buffer=4., offset_scale=2.)
    fills = s._replay_fills(orders, future[s.CLEAR], shifts=SHIFTS)
    pnl = pd.DataFrame({f"stress_{shift:g}": fill * actual.reindex(future.index) - shift * fill.abs()
                        for shift, fill in zip(SHIFTS, fills)})
    summary = pnl.groupby(pnl.index.tz_localize(None).to_period("Q")).sum()
    summary.index = summary.index.astype(str)
    summary.loc["2024 total"] = pnl.sum()
    return summary


def main():
    """Read an extracted local archive and report physical forecast errors and retrospective cash."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    path = parser.parse_args().archive
    history = s.indexed(pd.read_parquet(path / "prices_hourly"))
    revisions_cache = path / "revisions_hourly_v3.parquet"
    revisions = (pd.read_parquet(revisions_cache) if revisions_cache.exists()
                 else s.compute_revisions_from_rows(pd.read_parquet(path / "forecasts")))
    history = s.attach_revisions(s.attach_commodities(history, s.load_commodities(path)), revisions)
    extra = extension_features(pd.read_parquet(path / "thermal_notices"), history)
    released = history.dropna(subset=[s.CLEAR, s.SETTLE])
    train = released.loc[released.index + HOUR <= GATE]
    future = released.loc["2024"]
    model = s.fit_settlement(train)
    da, spread, _ = s.predict_components(model, future, history_context=history)
    print("\nEUR at 1 MW with fixed zero-team prices and strict limit crossings")
    print("Baseline\n", cash(da, spread, future, history).round(2).to_string())
    _, train_x = s.build_feature_matrices(train, history_context=train)
    _, test_x = s.build_feature_matrices(future, history_context=history)
    y = train[s.SETTLE] - train[s.CLEAR]
    gap = future.thermal_announced_mw - future.thermal_available_mw
    for name, expected in extra.items():
        expected = expected.reindex(future.index)
        affected = expected.gt(0)
        adjusted = gap - expected
        print(f"\n{name}: {affected.sum()} affected hours on {future.loc[affected, 'delivery_day'].nunique()} days")
        print(f"Thermal MAE in MW (baseline → adjusted), affected {gap[affected].abs().mean():.2f} → "
              f"{adjusted[affected].abs().mean():.2f}, all 2024 {gap.abs().mean():.2f} → {adjusted.abs().mean():.2f}")
        x_train = train_x.assign(planned_extension_mw=extra[name].reindex(train.index))
        x_test = test_x.reindex(columns=train_x.columns).assign(planned_extension_mw=expected)
        ridge = clone(model.spread_ridge).fit(x_train, y)
        tree = clone(model.spread_hgb).fit(x_train, y)
        challenger = (ridge.predict(x_test) + tree.predict(x_test)) / 2
        print(cash(da, challenger, future, history).round(2).to_string())


if __name__ == "__main__":
    main()
