"""Reproduce zero-team settlement diagnostics through 2024-04-18 UTC."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

PRICE = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"
SPLITS = [("2023-07-01", "2023-10-01"), ("2023-10-01", "2024-01-01"),
          ("2024-01-01", "2024-04-19")]


def read(root, name):
    """Read organizer monthly tables on the UTC timestamp index."""
    data = pd.concat(pd.read_parquet(p) for p in sorted((root / name).glob("*.parquet"))
                     if p.stem <= "2024-04")
    return data.set_index("delivery_utc", verify_integrity=True).sort_index().loc[:"2024-04-18"]


def build(root):
    """Join observed outcomes and engineer gate-safe predictors at an hourly grain."""
    quarter, outlook, truth, hourly = (read(root, n) for n in
                                       ("prices_15m", "outlook_15m", "base_truth_15m", "prices_hourly"))
    hour = quarter.index.floor("h")
    prices = quarter.assign(hour=hour, pos=quarter.index.minute).pivot(index="hour", columns="pos", values=SETTLE)
    frame = hourly[[PRICE, SETTLE]].join(prices.dropna(), how="inner").dropna()
    print("Coverage", hourly.index.min(), hourly.index.max(), len(hourly), "complete", len(frame))
    print("Max settlement reconciliation error", (frame[SETTLE] - frame[prices.columns].mean(axis=1)).abs().max())
    frame["spread"] = frame[SETTLE] - frame[PRICE]
    frame["range"] = frame[prices.columns].max(axis=1) - frame[prices.columns].min(axis=1)
    quarter_spreads = frame[prices.columns].sub(frame[PRICE], axis=0)
    extreme = quarter_spreads.abs().to_numpy().argmax(axis=1)
    frame["dominant_share"] = quarter_spreads.abs().max(axis=1) / quarter_spreads.abs().sum(axis=1)
    frame["drop_extreme"] = (quarter_spreads.sum(axis=1) - quarter_spreads.to_numpy()[np.arange(len(frame)), extreme]) / 3
    frame["mixed"] = (quarter_spreads.min(axis=1) < 0) & (quarter_spreads.max(axis=1) > 0)
    forecast = pd.DataFrame({tech: outlook.filter(regex=fr"^{tech}_forecaster_").mean(axis=1)
                             for tech in ["load", "wind", "solar"]})
    forecast["residual"] = forecast["load"] - forecast["solar"] - forecast["wind"]
    grouped = forecast.groupby(forecast.index.floor("h"))
    for tech in forecast:
        frame[tech] = grouped[tech].mean()
    frame["fc_range"] = grouped["residual"].max() - grouped["residual"].min()
    frame["fc_ramp"] = grouped["residual"].last() - grouped["residual"].first()
    for tech, truth_col in {"solar": "solar_mw", "wind": "wind_mw", "load": "demand_mw"}.items():
        error = (truth[truth_col] - forecast[tech]).groupby(truth.index.floor("h")).mean()
        frame[f"lag_{tech}_err"] = error.shift(48, freq="h")
    for col in [PRICE, SETTLE, "spread", "range"]:
        frame[f"lag_{col}"] = frame[col].shift(48, freq="h")
    frame["hour"] = frame.index.hour
    frame["weekend"] = (frame.index.dayofweek >= 5).astype(int)
    frame["month"] = frame.index.month
    return frame


def reg(train, test, y, features):
    """Fit fixed ridge regression with training-only feature scaling and predict test outcomes."""
    center = train[features].mean()
    scale = train[features].std().replace(0, 1)
    X = (train[features] - center) / scale
    target = train[y] - train[y].mean()
    beta = np.linalg.solve(X.T @ X + 50 * np.eye(len(features)), X.T @ target)
    return ((test[features] - center) / scale) @ beta + train[y].mean()


def main(root):
    """Print time-split settlement diagnostics and one-MWh conditional-limit results."""
    frame = build(root)
    for start, end in SPLITS:
        train = frame[frame.index < pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=1)]
        test = frame[(frame.index >= start) & (frame.index < end)]
        tail = test[test.spread.abs() >= train.spread.abs().quantile(.95)]
        print(start, "n, mean, |S|, top5 cut, N, share abs, quarter range tail/all, dominant share tail/all, mixed tail/all, sign flip tail/all",
              len(test), *np.round([test.spread.mean(), test.spread.abs().mean(), train.spread.abs().quantile(.95),
                                   len(tail), tail.spread.abs().sum()/test.spread.abs().sum(),
                                   tail.range.median(), test.range.median(), tail.dominant_share.median(), test.dominant_share.median(),
                                   tail.mixed.mean(), test.mixed.mean(),
                                   (tail.spread * tail.drop_extreme <= 0).mean(), (test.spread * test.drop_extreme <= 0).mean()], 3))
        print("Calendar means month", test.groupby("month").spread.mean().round(1).to_dict(),
              "weekend", test.groupby("weekend").spread.mean().round(1).to_dict(),
              "six-hour blocks", test.groupby(test.hour // 6).spread.mean().round(1).to_dict())
        high_ramp = test.fc_range >= train.fc_range.quantile(.9)
        groups = [test.hour, test.month]
        adjusted = test[["fc_range", "range", "spread"]].copy()
        adjusted["spread"] = adjusted.spread.abs()
        adjusted -= adjusted.groupby(groups).transform("mean")
        print("Within-hour/month forecast range corr with price range and |spread|",
              adjusted.corr().fc_range.round(3).to_dict())
        print("Forecast high range N; spread abs, price range median high/other", high_ramp.sum(),
              test.groupby(high_ramp).agg(spread_abs=("spread", lambda s: s.abs().mean()), price_range=("range", "median")).round(2).to_dict())
    hist = pd.get_dummies(frame[["hour", "month"]].astype(str), dtype=float)
    frame = frame.join(hist)
    base = list(hist) + ["weekend", "load", "solar", "wind"]
    variants = {"calendar": list(hist) + ["weekend"], "base": base,
                "ramp": base + ["fc_range", "fc_ramp"],
                "lag prices": base + [f"lag_{c}" for c in [PRICE, "spread", "range"]],
                "lag errors": base + [f"lag_{c}_err" for c in ["load", "solar", "wind"]]}
    frame = frame.dropna(subset=list(set(sum(variants.values(), []))))
    for start, end in SPLITS:
        train = frame[frame.index < pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=1)]
        test = frame[(frame.index >= start) & (frame.index < end)]
        spread = test.spread
        cap = train.spread.abs().quantile(.95)
        pred_clear = reg(train, test, PRICE, variants["lag prices"])
        print("MODELS", start, len(test), "clear MAE/bias/lag-clearing corr",
              *np.round([(test[PRICE]-pred_clear).abs().mean(), (pred_clear-test[PRICE]).mean(),
                         test[PRICE].corr(test[f"lag_{PRICE}"])], 3), "lag error corr",
              test[["spread", "lag_spread", "lag_wind_err", "lag_load_err", "lag_solar_err"]].corr().spread.round(3).to_dict())
        for name, features in variants.items():
            pred = reg(train, test, "spread", features)
            sign = np.sign(pred)
            pnl = sign * spread
            print(name, "spread MAE, raw/clipped EUR per hour, range MAE",
                  *np.round([(spread - pred).abs().mean(), pnl.mean(), pnl.clip(-cap, cap).mean(),
                             (test.range - reg(train, test, "range", features)).abs().mean()], 3))
            if name == "base":
                print("Buy allocation", (sign > 0).mean(),
                      "always buy/sell €/candidate", spread.mean(), -spread.mean())
                for cushion in [-20, 0, 20, 40]:
                    limit = pred_clear + sign * cushion
                    fill = sign * (limit - test[PRICE]) > 0
                    by_day = (pnl * fill).groupby(test.index.floor("D")).sum()
                    print("limit cushion", cushion,
                          "fill %, raw/clipped/stress €/candidate, buy/sell €/fill, loss day %, worst day EUR, lost/gained tail EUR",
                          *np.round([fill.mean()*100, (pnl*fill).mean(), (pnl.clip(-cap, cap)*fill).mean(),
                                     ((pnl - 5)*fill).mean(),
                                     pnl[fill & (sign > 0)].mean(), pnl[fill & (sign < 0)].mean(),
                                     100*(by_day < 0).mean(), by_day.min(),
                                     pnl[fill & (pnl < -cap)].sum(), pnl[fill & (pnl > cap)].sum()], 3))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("history", type=Path, help="unpacked organizer history directory")
    main(cli.parse_args().history)
