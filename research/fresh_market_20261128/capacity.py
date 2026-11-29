"""Gate-available load and thermal capacity analysis on the discovery dates."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

DAY_AHEAD = "day_ahead_price_eur_mwh"
SETTLEMENT = "realised_price_eur_mwh"
SPREAD = "spread_eur_mwh"
FUELS = ["nuclear_off", "gas_off", "coal_off", "lignite_off"]


def read(root, category):
    """Read original monthly parquet partitions for one historical category."""
    return pd.concat(map(pd.read_parquet, sorted((root / category).glob("*.parquet"))))


def outage_features(hourly, quarter, notices):
    """Return hourly announced outage MW by inferred fuel and reconcile the total."""
    types = {"NUC": FUELS[0], "CCG": FUELS[1], "OCG": FUELS[1],
             "COA": FUELS[2], "LIG": FUELS[3]}
    rows = []
    quarter = quarter.set_index("delivery_utc")
    for day, hours in hourly.groupby("date", sort=True):
        # A revision can move an outage away from delivery, so select it first.
        eligible = notices.loc[notices.published_utc <= hours.gate_utc.iloc[0]]
        latest = eligible.sort_values(["version", "published_utc"]).drop_duplicates(
            "event_id", keep="last"
        )
        timestamps = pd.date_range(day, periods=96, freq="15min")
        active = latest[(latest.start_utc <= timestamps[-1]) &
                        (latest.end_utc > timestamps[0])]
        loss = pd.DataFrame(0.0, columns=FUELS, index=timestamps)
        for unit, events in active.groupby("unit_id"):
            unit_loss = np.zeros(len(timestamps))
            for event in events.itertuples():
                overlap = (timestamps >= event.start_utc) & (timestamps < event.end_utc)
                unit_loss[overlap] = np.maximum(unit_loss[overlap], event.unavailable_mw)
            loss[types[unit[:3]]] += unit_loss
        loss["implied_gross_mw"] = (
            loss.sum(axis=1) + quarter.loc[timestamps, "thermal_announced_mw"]
        )
        rows.append(loss.groupby(loss.index.floor("h")).mean())
    return pd.concat(rows)


def features(root):
    """Build the discovery panel, returning hourly features and the withheld-date count."""
    prices = read(root, "prices_hourly").sort_values("delivery_utc").set_index("delivery_utc")
    prices["date"] = prices.index.normalize()
    coverage = prices.groupby("date")[SPREAD].agg(["size", "count"])
    complete = coverage.index[(coverage["size"] == 24) & (coverage["count"] == 24)]
    development = complete[: int(len(complete) * 0.65)]
    development = development[development < pd.Timestamp("2024-07-01", tz="UTC")]
    panel = prices.loc[prices.date.isin(development)].copy()
    panel["hour"] = panel.index.hour
    panel["dayofweek"] = panel.index.dayofweek
    panel["weekend"] = panel.dayofweek >= 5
    panel["month_sin"] = np.sin(2 * np.pi * (panel.index.month - 1) / 12)
    panel["month_cos"] = np.cos(2 * np.pi * (panel.index.month - 1) / 12)
    for source in ("load", "wind", "solar"):
        providers = panel.filter(like=f"{source}_forecaster_")
        panel[source] = providers.mean(axis=1)
        panel[source + "_disagreement"] = providers.std(axis=1)
    panel["net_load"] = panel.load - panel.wind - panel.solar
    panel["headroom"] = panel.thermal_announced_mw - panel.net_load
    for col in ("load", "net_load", "thermal_announced_mw"):
        panel[col + "_ramp"] = panel.groupby("date")[col].diff()
    panel["cold_evening"] = (panel.index.month.isin([11, 12, 1, 2]) &
                             panel.hour.between(15, 20))
    breakdown = outage_features(panel, read(root, "outlook_15m"), read(root, "thermal_notices"))
    return panel.join(breakdown, validate="one_to_one"), len(complete) - len(development)


def model(x, y):
    """Fit a fixed shallow boosting model to targets in EUR/MWh."""
    return HistGradientBoostingRegressor(max_iter=120, max_leaf_nodes=12,
                                          min_samples_leaf=100, l2_regularization=10,
                                          random_state=1128).fit(x, y)


def weekly_interval(values):
    """Estimate a descriptive 95% interval by resampling UTC calendar weeks."""
    week = values.index.normalize() - pd.to_timedelta(values.index.dayofweek, unit="D")
    blocks = values.groupby(week).agg(["sum", "count"])
    indices = np.random.default_rng(1128).integers(len(blocks), size=(3000, len(blocks)))
    replica = blocks["sum"].to_numpy()[indices].sum(axis=1)
    replica /= blocks["count"].to_numpy()[indices].sum(axis=1)
    return np.quantile(replica, [0.025, 0.975])


def evaluate(panel):
    """Score expanding-window models on contiguous development blocks."""
    calendar = ["hour", "dayofweek", "weekend", "month_sin", "month_cos"]
    renewable = calendar + ["wind", "solar"]
    demand = renewable + ["load", "load_disagreement", "net_load"]
    aggregate = demand + ["thermal_announced_mw", "headroom"]
    fuel = aggregate + FUELS
    ramp = fuel + ["load_ramp", "net_load_ramp", "thermal_announced_mw_ramp",
                   "cold_evening"]
    inputs = {"calendar": calendar, "renewables": renewable, "load": demand,
              "aggregate": aggregate, "fuel": fuel, "ramp": ramp,
              "load ramp only": renewable + ["load_ramp"],
              "net ramp only": renewable + ["net_load_ramp"],
              "nuclear only": renewable + ["nuclear_off"]}
    predictions = []
    labels = [SPREAD, DAY_AHEAD, SETTLEMENT]
    dates = panel.date.unique()
    for start, end in zip((180, 270, 360), (270, 360, len(dates))):
        # Drop the preceding delivery date because it is incomplete at this gate.
        train = panel.loc[panel.date < dates[start - 1]]
        valid = panel.loc[(panel.date >= dates[start]) & (panel.date <= dates[end - 1])]
        result = valid[labels].assign(fold=start, date=valid.date)
        for name, columns in inputs.items():
            for target in labels:
                result[name + target] = model(train[columns], train[target]).predict(valid[columns])
        predictions.append(result)
    scores = pd.concat(predictions)
    for target in labels:
        print("\nTARGET", target)
        baseline = scores["renewables" + target]
        for name in inputs:
            prediction = scores[name + target]
            error = prediction - scores[target]
            if target == SPREAD:
                payoff = np.sign(prediction) * scores[target]
                paired = payoff - np.sign(baseline) * scores[target]
                parts = payoff.groupby(scores.fold).mean().round(2).tolist()
                print(name, "MAE", round(error.abs().mean(), 2), "payoff",
                      round(payoff.mean(), 2), parts, "delta CI", weekly_interval(paired).round(2))
            else:
                print(name, "MAE", round(error.abs().mean(), 2),
                      error.abs().groupby(scores.fold).mean().round(2).tolist())
    return scores


def contrasts(panel, scores):
    """Print fixed extreme-feature contrasts and exploratory price controls."""
    features = ["load", "net_load", "headroom", *FUELS, "load_ramp", "net_load_ramp"]
    first = panel.iloc[:180 * 24]
    validation = panel.loc[scores.index].copy()
    for name in features + ["weekend", "cold_evening"]:
        if name in features:
            low, high = first[name].quantile([0.2, 0.8])
            if low == high:
                low = first[name].min()
                high = first[name].max()
            flags = np.where(validation[name] >= high, "high",
                             np.where(validation[name] <= low, "low", "mid"))
            validation["bucket"] = np.where(validation[name].notna(), flags, "mid")
        else:
            low, high = 0, 1
            validation["bucket"] = np.where(validation[name], "high", "low")
        # Outcome-derived DA strata are strictly diagnostic and may induce selection.
        diagnostic = validation.assign(price_bin=pd.cut(
            validation[DAY_AHEAD], [-np.inf, 10, 40, 80, 120, np.inf]
        ))
        hours = diagnostic.groupby("bucket")[SPREAD].size()
        stats = diagnostic.groupby("bucket")[[DAY_AHEAD, SETTLEMENT, SPREAD]].mean()
        within_da = diagnostic.groupby(["price_bin", "bucket"], observed=True)[SPREAD].agg(
            ["size", "mean"]
        ).unstack()
        # Remove hour-specific calendar/renewable spread predictions fit before each fold.
        diagnostic["residual"] = diagnostic[SPREAD] - scores["renewables" + SPREAD]
        fold = diagnostic.groupby([scores.fold, "bucket"])[[SPREAD, "residual"]].mean()
        print("\n", name, "thresholds", low, high, "\n", hours.to_dict(),
              "\n", stats.round(2).to_string(), "\n", within_da.round(2).to_string(),
              "\n", fold.round(2).unstack().to_string())
    baseline = scores["renewables" + SPREAD]
    for name in ["load_ramp", "net_load_ramp", "nuclear_off"]:
        low, high = first[name].quantile([0.2, 0.8])
        side = np.select([validation[name] >= high, validation[name] <= low], [1, -1])
        # Both thresholds and a moderate-spread override width are fixed in advance.
        for width in [0, 5, 10]:
            signal = np.where((side != 0) & (baseline.abs() <= width), side, np.sign(baseline))
            gain = pd.Series((signal - np.sign(baseline)) * scores[SPREAD], index=scores.index)
            print(name, "override", width, "changed", sum(signal != np.sign(baseline)),
                  "mean gain", gain.mean(), "CI", weekly_interval(gain))
    validation["low_headroom"] = validation.headroom <= first.headroom.quantile(0.2)
    validation["ramp_bucket"] = np.select(
        [validation.load_ramp >= first.load_ramp.quantile(.8),
         validation.load_ramp <= first.load_ramp.quantile(.2)], ["up", "down"], default="middle"
    )
    validation["residual"] = validation[SPREAD] - baseline
    print("\nRamp/headroom interaction",
          validation.groupby(["low_headroom", "ramp_bucket"])[[SPREAD, "residual"]]
          .agg(["size", "mean"]).round(2).to_string())


if __name__ == "__main__":
    cache = Path.home() / ".cache/sfhackathon/history"
    default = cache / "bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
    panel, withheld = features(Path(sys.argv[1]) if len(sys.argv) > 1 else default)
    print(panel.index.min(), panel.index.max(), len(panel), "withheld complete dates", withheld)
    print(panel[["implied_gross_mw", "load", "wind", "solar", "headroom", *FUELS]].describe())
    print("Implied gross MW counts", panel.implied_gross_mw.value_counts().head(10).to_dict())
    print("Outlook duplicates per product", panel.index.duplicated().sum())
    print("Spread identity max absolute difference", (panel[SETTLEMENT] - panel[DAY_AHEAD] - panel[SPREAD]).abs().max())
    print(panel.groupby(panel.index.tz_localize(None).to_period("Q"))[[SPREAD, DAY_AHEAD, SETTLEMENT]].mean())
    predictions = evaluate(panel)
    contrasts(panel, predictions)
