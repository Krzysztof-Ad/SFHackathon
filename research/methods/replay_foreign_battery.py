"""Select a Czech structural price forecast, or evaluate its frozen foreign transfer."""

import argparse
import json

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Lasso, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from replay_battery_dispatch import BUY, DEST, SELL, WEAR
from replay_spread_models import price_panels


DAYS = pd.date_range("2025-10-01", "2026-11-25")
MONTHS = pd.date_range("2026-04-01", "2026-11-01", freq="MS")
WEATHER = ["temperature_2m_previous_day2", "wind_speed_10m_previous_day2",
           "shortwave_radiation_previous_day2"]
CANDIDATES = ["hour + profile", "hour + ramp", "hour + blend"]
ACTIVE = ["fixed", "D-1", "D-7", "mean28", "SMA30", "direct boost", "LEAR-style"]
WINNER = "hour + blend"


def local_panel(seconds, values, zone, minutes):
    """Align timestamped UTC values to local slots, leaving nonordinary or incomplete days missing."""
    time = pd.to_datetime(seconds, unit="s", utc=True).tz_convert(zone)
    local = time.tz_localize(None)
    frame = pd.DataFrame({"day": local.normalize(), "slot": (local.hour*60 + local.minute)//minutes,
                          "value": values})
    valid = (local.minute % minutes == 0) & (local.second == 0)
    if not valid.all():
        raise ValueError("Input times fall outside the expected interval grid.")
    counts = frame.groupby("day").slot.transform("size")
    unique = ~frame.duplicated(["day", "slot"], keep=False)
    clean = frame.loc[counts.eq(1440//minutes) & unique]
    return clean.pivot(index="day", columns="slot", values="value").reindex(
        index=DAYS, columns=range(1440//minutes)).to_numpy(dtype=float)


def inputs(args):
    """Return local-quarter auction curves and local-hour gate-vintage weather in the requested zone."""
    if args.cz_workbooks:
        price = price_panels(args.cz_workbooks)[0].reindex(DAYS).to_numpy()
    else:
        with open(args.price) as source:
            raw = json.load(source)
        price = local_panel(raw["unix_seconds"], raw["price"], args.zone, 15)
    with open(args.weather) as source:
        raw = json.load(source)["hourly"]
    weather = np.stack([local_panel(raw["time"], raw[name], args.zone, 60) for name in WEATHER], axis=2)
    return price, weather


def previous(panel, lag):
    """Shift daily rows by calendar days while preserving the missing prefix and DST gaps."""
    result = np.full_like(panel, np.nan)
    result[lag:] = panel[:-lag]
    return result


def recent(price, days):
    """Average the preceding calendar window's available same-quarter prices, with minimum 20."""
    return pd.DataFrame(price).shift(1).rolling(days, min_periods=20).mean().to_numpy()


def neighbors(panel):
    """Return preceding and following hourly values, extending the boundary hour at midnight."""
    return np.concatenate([panel[:, :1], panel[:, :-1]], axis=1), np.concatenate(
        [panel[:, 1:], panel[:, -1:]], axis=1)


def boost_features(curve, weather, slots):
    """Return pooled direct-regression features for each hour or quarter, available before clearing."""
    width = slots // 24
    hours = np.arange(slots) / width
    shape = (len(curve), slots)
    daily = lambda series: np.broadcast_to(np.asarray(series)[:, None], shape)
    slot = lambda series: np.broadcast_to(series[None, :], shape)
    w = np.repeat(weather, width, axis=1)
    columns = [slot(np.sin(2*np.pi*hours/24)), slot(np.cos(2*np.pi*hours/24)),
               slot(np.arange(slots)%width), daily(DAYS.dayofweek),
               daily(np.sin(2*np.pi*DAYS.dayofyear/365.25)), daily(np.cos(2*np.pi*DAYS.dayofyear/365.25))]
    for lag in [1, 2, 3, 7]:
        prior = previous(curve, lag)
        columns.extend([prior, daily(prior.mean(axis=1))])
    columns.append(recent(curve, 28))
    columns.extend(w[:, :, j] for j in range(w.shape[2]))
    for j in range(w.shape[2]):
        columns.append(daily(weather[:, :, j].mean(axis=1)))
    return np.stack(columns, axis=2)


def fit_boost(features, target, train, test):
    """Fit a squared-error gradient booster on preceding days and predict complete delivery curves."""
    model = HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=15, learning_rate=.08,
                                          min_samples_leaf=35, early_stopping=False, random_state=17)
    model.fit(features[train].reshape(-1, features.shape[-1]), target[train].ravel())
    return model.predict(features[test].reshape(-1, features.shape[-1])).reshape(test.sum(), -1)


def shape_features(hourly, quarter_profile, weather):
    """Return ramp, weather-change and recent shape regressors for four within-hour deviations."""
    left, right = neighbors(hourly)
    solar = weather[:, :, 2]
    solar_left, solar_right = neighbors(solar)
    angle = np.arange(24)*np.pi/12
    columns = [hourly-left, right-hourly, solar-solar_left, solar_right-solar, solar,
               np.broadcast_to(np.sin(angle), hourly.shape), np.broadcast_to(np.cos(angle), hourly.shape)]
    return np.concatenate([np.stack(columns, axis=-1), quarter_profile], axis=2)


def schedules(forecasts):
    """Solve the repository's same quarter-by-quarter battery DP for a batch of daily curves."""
    count, quarters = forecasts.shape
    value = np.full((count, len(DEST)), -np.inf)
    value[:, 0] = 0
    actions = np.empty((quarters, count, len(DEST)), dtype=np.uint8)
    for q in reversed(range(quarters)):
        possible = forecasts[:, q, None, None]*(SELL-BUY) - WEAR*SELL + value[:, DEST]
        actions[q] = possible.argmax(axis=2)
        value = possible.max(axis=2)
    states = np.zeros(count, dtype=int)
    bought, sold = np.zeros_like(forecasts), np.zeros_like(forecasts)
    for q in range(quarters):
        action = actions[q, np.arange(count), states]
        bought[:, q], sold[:, q] = BUY[states, action], SELL[states, action]
        states = DEST[states, action]
    return bought, sold


def replay(price, weather, development):
    """Run monthly per-zone walk-forward fits, returning comparable daily net cash and MWh."""
    hourly = price.reshape(-1, 24, 4).mean(axis=2)
    residual = price.reshape(-1, 24, 4) - hourly[:, :, None]
    mean28, mean30 = recent(price, 28), recent(price, 30)
    profile = mean28.reshape(-1, 24, 4)
    profile = profile - profile.mean(axis=2, keepdims=True)
    x_hour = boost_features(hourly, weather, 24)
    x_direct = boost_features(price, weather, 96)
    x_shape = shape_features(hourly, profile, weather)
    # Cross-hour price and weather profiles for each direct Lasso output, following LEAR's calendar lags.
    lear = np.column_stack([*(previous(hourly, l) for l in (1, 2, 3, 7)),
                            *(values.reshape(len(DAYS), -1) for values in
                              (weather, previous(weather, 1), previous(weather, 7))),
                            np.eye(7)[DAYS.dayofweek]])
    candidates = CANDIDATES if development else [WINNER]
    complete = (np.isfinite(price).all(axis=1) & np.isfinite(lear).all(axis=1) &
                np.isfinite(mean30).all(axis=1) & np.isfinite(profile).all(axis=(1, 2)))
    rows = []
    for start in MONTHS:
        train = complete & (DAYS < start)
        test = complete & (DAYS >= start) & (DAYS < start + pd.offsets.MonthBegin(1))
        if not test.any() or train.sum() < 45:
            raise ValueError(f"Insufficient monthly coverage at {start.date()}")
        level = fit_boost(x_hour, hourly, train, test)
        direct = fit_boost(x_direct, price, train, test)
        # A standardized L1 penalty makes the fixed coefficient comparable across markets and target slots.
        ys = StandardScaler().fit(price[train])
        lasso = make_pipeline(StandardScaler(), Lasso(alpha=.05, max_iter=3000, tol=.001))
        lasso.fit(lear[train], ys.transform(price[train]))
        fit = make_pipeline(StandardScaler(), Ridge(alpha=30))
        fit.fit(x_shape[train].reshape(-1, x_shape.shape[-1]), residual[train].reshape(-1, 4))
        xs = shape_features(level, profile[test], weather[test])
        ramp = fit.predict(xs.reshape(-1, xs.shape[-1])).reshape(-1, 24, 4)
        ramp -= ramp.mean(axis=2, keepdims=True)
        forecasts = {"D-1": previous(price, 1)[test], "D-7": previous(price, 7)[test],
                     "mean28": mean28[test], "SMA30": mean30[test], "direct boost": direct,
                     "LEAR-style": ys.inverse_transform(lasso.predict(lear[test])), "oracle": price[test]}
        shapes = [profile[test], ramp, .5*(profile[test]+ramp)]
        for name, shape in zip(CANDIDATES, shapes):
            if name in candidates:
                forecasts[name] = (level[:, :, None]+shape).reshape(-1, 96)
        for name in ["idle", "fixed", *forecasts]:
            if name in forecasts:
                charge, discharge = schedules(forecasts[name])
            else:
                charge, discharge = np.zeros_like(level.repeat(4, axis=1)), np.zeros_like(price[test])
                if name == "fixed":
                    charge[:, :8], discharge[:, 72:80] = .25, .225
            gross = ((discharge-charge)*price[test]).sum(axis=1)
            rows.extend(zip(DAYS[test], [name]*test.sum(), gross, discharge.sum(axis=1), charge.sum(axis=1)))
    return pd.DataFrame(rows, columns=["day", "method", "gross", "sold", "bought"])


def report(rows, development):
    """Show net/cost/risk, oracle capture and paired comparisons on common eligible days."""
    rows["net"] = rows.gross - WEAR*rows.sold
    rows["stress"] = rows.gross - 12*rows.sold
    pnl = rows.pivot(index="day", columns="method", values="net").sort_index()
    net = pnl.sum()
    name = net[CANDIDATES].idxmax() if development else WINNER
    for method, group in rows.groupby("method", sort=False):
        daily = pnl[method]
        wealth = daily.cumsum()
        print(method, "days/gross/net4/net12/in/out/worst/DD/positive",
              len(group), *np.round([group.gross.sum(), daily.sum(), group.stress.sum(),
              group.bought.sum(), group.sold.sum(), daily.min(), (wealth.cummax().clip(lower=0)-wealth).max()], 2),
              int((daily>1e-8).sum()))
    print("chosen", name, "net", net[name], "median", net[ACTIVE].median(),
          "strongest", net[ACTIVE].idxmax(), net[ACTIVE].max(),
          "fraction beaten", (net[name] > net[ACTIVE]).mean(), "oracle fraction", net[name]/net.oracle)
    print("Monthly net EUR:\n", pnl.groupby(pnl.index.to_period("M")).sum().round(1).to_string())
    print("Common calendar:", ",".join(pnl.index.strftime("%Y-%m-%d")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--cz-workbooks", nargs=2)
    group.add_argument("--price", help="Energy-Charts quarter-hour price JSON; frozen transfer only")
    parser.add_argument("--weather", required=True, help="ICON previous-day-two weather with UNIX timestamps")
    parser.add_argument("--zone", default="Europe/Prague", help="IANA delivery timezone")
    parser.add_argument("--dates", help="Comma-separated eligible-date intersection for a common two-zone report")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        rows = replay(*inputs(args), bool(args.cz_workbooks))
        if args.dates:
            if args.cz_workbooks:
                parser.error("--dates applies only to frozen foreign comparisons.")
            dates = pd.to_datetime(args.dates.split(","))
            if not dates.isin(rows.day).all():
                parser.error("Requested dates include an ineligible delivery day.")
            rows = rows[rows.day.isin(dates)]
        report(rows, bool(args.cz_workbooks))
