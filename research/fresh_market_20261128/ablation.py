"""Refit and replay masked versions of the frozen conditional book on validation only."""

from unittest.mock import patch

import numpy as np
import pandas as pd

import compare
from sfhackathon.fresh_market_data import (HISTORY, LABELS, forecast_revisions,
                                         gate_features, historical_panel)

MASKS = {
    "full": r"(?!)",
    "CO2": r"^co2$",
    "coal": r"^coal$",
    "gas": r"^gas$",
    "all commodities": r"^(co2|coal|gas)$",
    "wind revisions": r"^rev_wind_(9|17)$",
    "solar revisions": r"^rev_solar_(9|17)$",
    "load revisions": r"^rev_load_(9|17)$",
    "all revisions": r"^rev_(wind|solar|load)_(9|17)$",
    "all recent errors": r"^recent_.*_error$",
    "announced thermal": r"^thermal_announced_mw$",
    "wind forecast levels": r"^wind_forecaster_",
    "solar forecast levels": r"^solar_forecaster_",
    "wind forecasts and revisions": r"^(wind_forecaster_|rev_wind_(9|17)$)",
}


def main():
    """Print validation P&L, paired daily block intervals, and month-by-month differences."""
    start, end = compare.PERIODS["validation"]
    start_utc, end_utc = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    history = historical_panel().loc[lambda frame: frame.index < end_utc]
    rev = pd.concat([
        forecast_revisions(pd.read_parquet(path))
        for path in sorted((HISTORY / "forecasts").glob("*.parquet"))
        if path.stem < end[:7]
    ]).sort_index()
    x, y = gate_features(history).join(rev), history[LABELS]
    dates = x.index[x.index >= start_utc]
    known = y.loc[dates, LABELS[:2]].notna().all(axis=1)
    dates = dates[known.groupby(dates.normalize()).transform("sum").eq(24)]
    print(f"Validation: {dates.min()} through {dates.max()}, {len(dates)} hours")
    print("Training cutoff (exclusive):", start_utc - pd.Timedelta(days=1))
    eligible = ((x.index < start_utc - pd.Timedelta(days=1))
                & y[LABELS[:3]].notna().all(axis=1))
    quotes = x.loc[eligible | x.index.isin(dates), ["co2", "coal", "gas"]]
    quotes = quotes.loc[~quotes.index.normalize().duplicated()]
    print("Daily eligible quote correlations\n", quotes.corr(method="spearman").round(2))
    books = {}
    with patch.object(compare, "MODELS", ["conditional"]):
        for name, pattern in MASKS.items():
            masked = x.copy()
            columns = x.filter(regex=pattern).columns
            masked.loc[:, columns] = np.nan
            print("Fit", name, list(columns), flush=True)
            books[name] = compare.order_books(masked, y, dates, start)["conditional"]
    result = compare.replay(books, y, "validation")
    days = result.groupby([result.time.dt.floor("D"), "model"]).pnl.sum().unstack()
    diff = days.rsub(days["full"], axis=0)
    rng = np.random.default_rng(42)
    block = 7
    starts = rng.integers(0, len(days) - block + 1, (10_000, (len(days) + block - 1) // block))
    indices = (starts[..., None] + np.arange(block)).reshape(len(starts), -1)[:, :len(days)]
    lower, upper = np.quantile(diff.to_numpy()[indices].sum(axis=1), [.025, .975], axis=0)
    summary = pd.DataFrame({
        "P&L EUR": days.sum(),
        "full minus masked EUR": diff.sum(),
        "95% low": lower,
        "95% high": upper,
        "filled abs MWh": result.groupby("model").net_mwh.apply(lambda qty: qty.abs().sum()),
    }).loc[list(MASKS)]
    print(summary.round(0).to_string())
    print("\nFull minus masked by month (EUR)")
    print(diff.groupby(days.index.strftime("%Y-%m")).sum().T.loc[list(MASKS)].round(0).to_string())


if __name__ == "__main__":
    main()
