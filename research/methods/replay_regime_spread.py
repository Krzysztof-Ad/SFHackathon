"""Replay the directional spread-persistence policy on the archive and released live hours."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from replay_physical_spread import with_live
from sfhackathon import strategy as v3
from sfhackathon.strategy_regime import HOUR, fit_regime, predict_regime, regime_features, regime_orders

STRESS = (0.0, 5.0, 15.0)
CAPS = {
    "price_floor_eur_mwh": -500.0,
    "price_cap_eur_mwh": 1200.0,
    "max_orders_per_side_per_product": 1,
    "max_buy_mw_per_product": 20.0,
    "max_sell_mw_per_product": 20.0,
}


def compare(train: pd.DataFrame, future: pd.DataFrame, context: pd.DataFrame) -> pd.DataFrame:
    """Fit on eligible labels, then return hourly EUR P&L and signed MWh at each stress level."""
    model = fit_regime(regime_features(train.index, train), train[v3.SETTLE] - train[v3.CLEAR])
    print(
        f"Fit on {len(train):,} candidate hours. Intercept {model.intercept_:+.2f}, "
        f"same-hour weight {model.coef_[0]:.3f}, trailing weight {model.coef_[1]:.3f}",
        flush=True,
    )
    features = regime_features(future.index, context)
    spread = predict_regime(model, features)
    da, v3_spread, _ = v3.predict_components(v3.fit_settlement(train), future, history_context=context)
    da = pd.Series(da, index=future.index)
    prior_da = pd.Series(context[v3.CLEAR].reindex(future.index - 24 * HOUR).to_numpy(), index=future.index)
    brief = {"products": future.index, "order_constraints": CAPS}

    market_spread = context[v3.SETTLE] - context[v3.CLEAR]
    observed_spread = market_spread.reindex(future.index)
    trailing = market_spread.rolling("24h", min_periods=24).mean()
    recent = trailing.reindex(future.index.normalize() - 13 * HOUR).to_numpy()
    blended = np.where(
        np.isfinite(recent),
        (1 - v3.MARKET_WEIGHT) * v3_spread + v3.MARKET_WEIGHT * recent,
        v3_spread,
    )
    conditional_scale = 1 / (1 - v3.BETA_EFF)
    books = {
        "V3 conditional": v3.build_ladder_orders(
            brief, da + conditional_scale * blended, cap_fraction=1 / 20, offset_scale=conditional_scale,
        ),
        "Marketable": regime_orders(brief, spread),
        "Previous DA limit": regime_orders(brief, spread, clearing_anchor=prior_da),
        "V3 DA limit": regime_orders(brief, spread, clearing_anchor=da),
    }

    results = {}
    for name, book in books.items():
        score = pd.DataFrame(index=future.index)
        fills = v3._replay_fills(book, future[v3.CLEAR], shifts=STRESS)
        for stress, filled in zip(STRESS, fills, strict=True):
            score[f"pnl{stress:g}"] = filled * observed_spread - stress * filled.abs()
        score["mwh"] = fills[0].abs()
        results[name] = score
    return pd.concat(results, axis="columns")


def report(score: pd.DataFrame, label: str) -> None:
    """Print cumulative EUR, worst daily EUR, and filled MWh for the selected hours."""
    if score.empty:
        return
    print(f"\n{label} ({len(score):,} hours, last delivery {score.index.max():%Y-%m-%d %H:%M UTC})")
    for name in score.columns.get_level_values(0).unique():
        policy = score[name]
        total = policy.sum()
        daily = policy.pnl0.groupby(policy.index.normalize()).sum()
        print(
            f"{name:19}  {total.pnl0:>9,.0f} / {total.pnl5:>9,.0f} / {total.pnl15:>9,.0f} EUR"
            f"  |  worst day {daily.min():>8,.0f}  |  {total.mwh:>5,.0f} MWh",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, help="Read-only SQLite ledger for the live replay")
    parser.add_argument("--live-end", help="Exclusive UTC live delivery date")
    args = parser.parse_args()

    archive = v3.indexed(pd.read_parquet(args.archive / "prices_hourly"))
    commodities = v3.load_commodities(args.archive)
    cached_revisions = args.archive / "revisions_hourly_v3.parquet"
    if cached_revisions.exists():
        revisions = pd.read_parquet(cached_revisions)
    else:
        revisions = v3.compute_revisions_from_rows(pd.read_parquet(args.archive / "forecasts"))
    archive = v3.attach_revisions(v3.attach_commodities(archive, commodities), revisions)
    clean = archive.dropna(subset=[v3.CLEAR, v3.SETTLE])
    first_2024_gate = pd.Timestamp("2023-12-31T12:00:00Z")
    train_2023 = clean.loc[clean.index + HOUR <= first_2024_gate]
    score_2024 = compare(train_2023, clean.loc["2024"], archive)
    report(score_2024, "2024")
    report(score_2024.loc[:"2024-06-30"], "2024 H1")
    report(score_2024.loc["2024-07-01":], "2024 H2")

    if args.ledger:
        combined = with_live(archive, commodities, args.ledger)
        live = combined.loc["2025":].dropna(subset=[v3.CLEAR, v3.SETTLE])
        live = live.loc[live.groupby(live.index.normalize())[v3.SETTLE].transform("size") == 24]
        if args.live_end:
            live = live.loc[live.index < pd.Timestamp(args.live_end, tz="UTC")]
        if not live.empty:
            first_2025_gate = pd.Timestamp("2024-12-31T12:00:00Z")
            train_to_gate = clean.loc[clean.index + HOUR <= first_2025_gate]
            score_live = compare(train_to_gate, live, combined)
            report(score_live, "Live")
            report(score_live.loc[:"2025-02-16"], "Live through February 16")
            report(score_live.loc["2025-02-17":], "Live from February 17")


if __name__ == "__main__":
    main()
