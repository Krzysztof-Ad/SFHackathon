"""Run with .venv/bin/python commodity.py [extracted history directory]."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

CUTOFF = pd.Timestamp("2024-04-19", tz="UTC")
TARGETS = ["day_ahead_price_eur_mwh", "realised_price_eur_mwh", "spread_eur_mwh"]
FUELS = ["gas", "coal", "co2"]
BASE = ["hour", "sin_year", "cos_year", "weekend", "load", "wind", "solar",
        "thermal_announced_mw", "residual", "wind_range", "solar_range", "load_range"]


def read_months(root, category, timestamp_filter):
    """Read organizer months and filter eligible UTC timestamps at the Parquet scan."""
    paths = sorted((root / category).glob("*.parquet"))
    return pd.concat(
        [pd.read_parquet(p, filters=[timestamp_filter]) for p in paths if p.stem <= "2024-04"],
        ignore_index=True,
    )


def load_panel(root):
    """Join UTC delivery-hour data to exact maturity quotes available by its gate."""
    hours = read_months(root, "prices_hourly", ("delivery_utc", "<", CUTOFF))
    hours = hours.sort_values("delivery_utc").copy()
    hours["day"] = hours.delivery_utc.dt.floor("D")
    days = hours[["day", "gate_utc"]].drop_duplicates()
    quotes = read_months(root, "commodity_quotes", ("trade_date", "<=", days.gate_utc.max()))
    quotes = days.merge(quotes, left_on="day", right_on="delivery_date")
    eligible = quotes[quotes.trade_date.le(quotes.gate_utc)].sort_values("trade_date")
    latest = eligible.drop_duplicates(["day", "commodity"], keep="last").copy()
    latest["age_hours"] = (latest.gate_utc - latest.trade_date).dt.total_seconds() / 3600
    print("Days, hours, complete target hours and quotes per commodity by age")
    print(len(days), len(hours), hours[TARGETS].notna().sum().to_dict())
    print(pd.crosstab(latest.commodity, latest.age_hours))
    hours = hours.merge(latest.pivot(index="day", columns="commodity", values="price"),
                        left_on="day", right_index=True, how="left", validate="m:1")
    for source in ("load", "wind", "solar"):
        members = hours.filter(regex=f"^{source}_forecaster_")
        hours[source] = members.median(axis=1)
        hours[f"{source}_range"] = members.max(axis=1) - members.min(axis=1)
    hours["hour"] = hours.delivery_utc.dt.hour
    season = hours.delivery_utc.dt.dayofyear * (2 * np.pi / 365.25)
    hours["sin_year"] = np.sin(season)
    hours["cos_year"] = np.cos(season)
    hours["weekend"] = hours.delivery_utc.dt.dayofweek.ge(5).astype(int)
    hours["residual"] = hours.load - hours.wind - hours.solar
    # Illustrative heat rates and emissions factors, expressed per MWh thermal.
    hours["gas_cost"] = (hours.gas + 0.202 * hours.co2) / 0.55
    hours["coal_cost"] = (hours.coal + 0.341 * hours.co2) / 0.38
    hours["gas_minus_coal"] = hours.gas_cost - hours.coal_cost
    hours["gas_minus_coal_alt"] = ((hours.gas + 0.202 * hours.co2) / 0.50
                                   - (hours.coal + 0.341 * hours.co2) / 0.42)
    return hours


def diagnostics(hours):
    """Print daily co-movement and hourly spread by fuel and residual-demand regime."""
    factors = FUELS + ["gas_cost", "coal_cost", "gas_minus_coal", "gas_minus_coal_alt"]
    daily = hours.groupby("day")[factors + TARGETS].mean()
    print("Daily levels correlation")
    print(daily.corr().round(2).to_string())
    print("Daily first differences correlation")
    print(daily.diff().corr().round(2).to_string())
    print("Daily cost quantiles")
    print(daily[factors].quantile([0, .25, .5, .75, 1]).round(2).to_string())
    print("Days with gas cheaper than coal")
    print(daily[["gas_minus_coal", "gas_minus_coal_alt"]].lt(0).sum())
    print("Hourly outcome means / counts grouped by residual-demand and cost-gap thirds")
    grouped = hours.groupby([pd.qcut(hours.residual, 3),
                             pd.qcut(hours.gas_minus_coal, 3)], observed=True)
    print(grouped[TARGETS].agg(["mean", "count"]).round(2).to_string())


def measure(hours):
    """Compare chronological forecasts for all three targets and an all-filled spread score."""
    windows = ["2023-10-01", "2024-01-01", "2024-03-01", "2024-04-19"]
    feature_sets = {"baseline": BASE, "raw fuels": BASE + FUELS,
                    "thermal costs": BASE + ["gas_cost", "coal_cost", "gas_minus_coal"]}
    price_ablation = {"gas only": BASE + ["gas"], "CO2 only": BASE + ["co2"],
                      "gas + CO2": BASE + ["gas", "co2"]}
    rows = []
    predictions = []
    price_rows = []
    execution_rows = []
    for start, end in zip(windows, windows[1:]):
        start, end = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
        # On D-1 noon, D-2 is the last completely released day.
        train = hours[hours.day.lt(start - pd.Timedelta(days=1))]
        test = hours[hours.day.ge(start) & hours.day.lt(end)]
        clearing_forecasts = {}
        direction_forecasts = {}
        for label, columns in (feature_sets | price_ablation).items():
            targets = TARGETS[:1] if label in price_ablation else TARGETS
            for target in targets:
                fit = train.dropna(subset=[target])
                scored = test.dropna(subset=[target])
                model = HistGradientBoostingRegressor(max_iter=150, max_leaf_nodes=15,
                                                      min_samples_leaf=50, random_state=42)
                pred = model.fit(fit[columns], fit[target]).predict(scored[columns])
                error = scored[target].to_numpy() - pred
                spread = target == TARGETS[2]
                pnl = np.sign(pred) * scored[target].to_numpy() if spread else np.nan
                rows.append([start.date(), label, target, np.abs(error).mean(),
                             np.sqrt(np.square(error).mean()), np.mean(pnl)])
                if target == TARGETS[0]:
                    clearing_forecasts[label] = pd.Series(pred, index=scored.index)
                    price_rows.append([start.date(), label, np.mean(np.abs(error) <= 5),
                                       np.mean(np.abs(error) <= 10), error.mean(),
                                       np.quantile(error, .10), np.quantile(error, .90)])
                if spread:
                    direction_forecasts[label] = pd.Series(np.sign(pred), index=scored.index)
                    predictions.append(pd.DataFrame({"day": scored.day, "model": label,
                                                     "pnl": pnl, "abs_error": np.abs(error)}))
        # Conservative price-taking fill at the baseline auction price on strict crossing.
        scored = test.dropna(subset=[TARGETS[0], TARGETS[2]])
        for side_model, direction in direction_forecasts.items():
            direction = direction.loc[scored.index]
            for price_model in ("baseline", "raw fuels"):
                distance = direction * (scored[TARGETS[0]] - clearing_forecasts[price_model])
                for cushion in (0, 5, 10, 20):
                    fills = distance.lt(cushion) & direction.ne(0)
                    pnl = direction * scored[TARGETS[2]] * fills
                    execution_rows.append([start.date(), side_model, price_model, cushion,
                                           fills.mean(), pnl.mean()])
    report = pd.DataFrame(rows, columns=["start", "model", "target", "MAE", "RMSE", "1MW PnL/h"])
    print(report.round(2).to_string(index=False))
    limits = pd.DataFrame(price_rows, columns=["start", "model", "within EUR 5",
                                               "within EUR 10", "bias", "p10", "p90"])
    print(limits.round(2).to_string(index=False))
    executions = pd.DataFrame(execution_rows, columns=["start", "side", "price",
                                                      "cushion", "fill rate", "1MW PnL/h"])
    print(executions.round(2).to_string(index=False))
    daily = pd.concat(predictions).groupby(["day", "model"])[["pnl", "abs_error"]].mean()
    wide = daily.unstack("model")
    rng = np.random.default_rng(42)
    # Resample 7-delivery-day blocks, retaining the dependence among 24 hourly products.
    indices = rng.integers(0, len(wide) - 6, size=(5000, (len(wide) + 6) // 7))
    indices = (indices[..., None] + np.arange(7)).reshape(5000, -1)[:, :len(wide)]
    for label in ("raw fuels", "thermal costs"):
        for metric in ("pnl", "abs_error"):
            delta = (wide[metric][label] - wide[metric]["baseline"]).to_numpy()
            print("Paired daily-weighted delta", label, metric, round(delta.mean(), 3),
                  np.quantile(delta[indices].mean(axis=1), [.025, .975]).round(3))


if __name__ == "__main__":
    cache = Path.home() / ".cache" / "sfhackathon" / "history"
    root = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else max(
        (p.parent for p in cache.glob("*/manifest.json")), key=lambda p: p.stat().st_mtime
    )
    panel = load_panel(root)
    diagnostics(panel)
    measure(panel)
