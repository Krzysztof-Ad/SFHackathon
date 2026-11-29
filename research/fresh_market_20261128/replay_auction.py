"""Run from the repository root with .venv/bin/python -m research.fresh_market_20261128.replay_auction."""

from pathlib import Path

import numpy as np
import pandas as pd

from src.fresh_market_auction import clear_book


def replay(history: Path) -> pd.DataFrame:
    """Compare one-sided quotes against raw prices and curves through April 18."""
    cutoff = pd.Timestamp("2024-04-19", tz="UTC")
    records = []
    for curve_file in sorted((history / "day_ahead_curves").glob("*.parquet")):
        if curve_file.stem > "2024-04":
            break
        curves = pd.read_parquet(curve_file)
        outcomes = pd.read_parquet(history / "prices_hourly" / curve_file.name).set_index("delivery_utc")
        for delivery, book in curves[curves["delivery_utc"] < cutoff].groupby("delivery_utc", sort=False):
            prices, supply, demand = book.drop(columns="delivery_utc").to_numpy().T
            outcome = outcomes.loc[delivery]
            baseline, _, _ = clear_book(prices, supply, demand, 0, 0, 0, 0)
            index = np.searchsorted(prices, baseline)
            volume = min(supply[index], demand[index])
            assert baseline == outcome.day_ahead_price_eur_mwh
            assert np.isclose(volume, outcome.day_ahead_volume_mw, atol=1e-7, rtol=0)
            buyer_step = supply[index] < demand[index]
            for side in (1, -1):
                for mw in (20, 60, 180):
                    for cushion in (0, 1, 3, 10, np.inf):
                        limit = baseline + side * cushion
                        if side == 1:
                            price, filled, _ = clear_book(prices, supply, demand, limit, mw, 0, 0)
                        else:
                            price, _, filled = clear_book(prices, supply, demand, 0, 0, limit, mw)
                        impact = side * (price - baseline)
                        assert impact >= -1e-10
                        assert 0 <= filled <= mw
                        assert filled == 0 or side * (limit - price) >= 0
                        if np.isinf(cushion):
                            assert np.isclose(filled, mw)
                        records.append(
                            (delivery, baseline, outcome.spread_eur_mwh, buyer_step, volume,
                             side, mw, cushion, impact, filled)
                        )
    return pd.DataFrame(records, columns=[
        "delivery", "baseline", "spread", "buyer_step", "volume", "side",
        "mw", "cushion", "impact", "filled",
    ])


def report(frame: pd.DataFrame) -> None:
    """Summarize fill, signed price impact and static-settlement impact cost."""
    hours = frame.drop_duplicates("delivery")
    print(f"{len(hours)} hours from {hours.delivery.min()} to {hours.delivery.max()}")
    print(hours.groupby("buyer_step").volume.agg(["size", "median"]).round(2))
    frame["cost"] = frame.impact * frame.filled
    frame["fill_pct"] = 100 * frame.filled / frame.mw
    frame["partial"] = (frame.filled > 1e-8) & (frame.fill_pct < 100 - 1e-8)
    frame["empty"] = frame.filled <= 1e-8
    frame["moved"] = frame.impact.abs() > 1e-8
    frame["oracle_pnl"] = (frame.side * frame.spread - frame.impact) * frame.filled
    frame["regime"] = pd.cut(frame.baseline, [-np.inf, 0, 50, 100, 150, np.inf], right=False)
    aggressive = frame[frame.cushion == np.inf]
    stats = dict(
        hours=("impact", "size"),
        mean_impact=("impact", "mean"),
        p90_impact=("impact", lambda x: x.quantile(0.9)),
        p99_impact=("impact", lambda x: x.quantile(0.99)),
        move_rate=("moved", "mean"),
        mean_cost_eur=("cost", "mean"),
    )
    print(aggressive.groupby(["side", "mw"]).agg(**stats).round(3).to_string())
    for regime in ("buyer_step", "regime"):
        print(aggressive.groupby([regime, "side", "mw"], observed=True).agg(**stats).round(3).to_string())
    print(frame.groupby(["side", "mw", "cushion"]).agg(
        fill_pct=("fill_pct", "mean"),
        partial_rate=("partial", "mean"),
        empty_rate=("empty", "mean"),
        mean_impact=("impact", "mean"),
        mean_impact_cost_eur=("cost", "mean"),
    ).round(3).to_string())
    print(frame[frame.side * frame.spread > 0].groupby(["mw", "cushion"]).agg(
        mean_oracle_pnl_eur=("oracle_pnl", "mean"),
        mean_oracle_fill_pct=("fill_pct", "mean"),
    ).round(3).to_string())


if __name__ == "__main__":
    archive = next(p for p in (Path.home() / ".cache/sfhackathon/history").iterdir()
                   if (p / "day_ahead_curves").is_dir())
    report(replay(archive))
