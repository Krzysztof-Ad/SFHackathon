"""Compare auction policies on organizer history and preview hourly limits from a live brief."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import RobustScaler

from sfhackathon import connect
from sf_hackathon_client import Order, download_history

CLEAR = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"
CACHE = Path.home() / ".cache" / "sfhackathon" / "history"
BUFFER = 5.0  # EUR/MWh margin for estimation error and adverse fills, not an exchange fee.


def features(frame):
    """Build model inputs from delivery timestamps and the published hourly outlook in MW."""
    hour = frame.index.hour
    x = pd.DataFrame(index=frame.index)
    x["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    x["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    x["weekend"] = (frame.index.dayofweek >= 5).astype(float)
    for source in ("load", "wind", "solar"):
        providers = frame.filter(regex=f"^{source}_forecaster_")
        x[source] = providers.mean(axis=1)
        for name in providers:
            x[name] = providers[name] - x[source]
    x["residual_load"] = x["load"] - x["wind"] - x["solar"]
    x["thermal"] = frame["thermal_announced_mw"]
    return x


def indexed(frame):
    """Sort one row per delivery hour on a unique UTC timestamp."""
    frame = frame.set_index("delivery_utc", verify_integrity=True).sort_index()
    frame.index = pd.to_datetime(frame.index, utc=True)
    return frame


def analog_quotes(x, z, clearing, settlement):
    """Choose non-crossing EUR/MWh limits from 160 similar training hours per forecast row."""
    medians = x.median().fillna(0)
    scaler = RobustScaler().fit(x.fillna(medians))
    neighbors = NearestNeighbors(n_neighbors=160).fit(scaler.transform(x.fillna(medians)))
    idx = neighbors.kneighbors(scaler.transform(z.fillna(medians)), return_distance=False)
    da = clearing[idx]
    spread = settlement[idx] - da
    # Sort once so cumulative gains describe all buys below or sells above each price.
    order = da.argsort(axis=1)
    da = np.take_along_axis(da, order, axis=1)
    spread = np.take_along_axis(spread, order, axis=1)
    buys = (spread - BUFFER).cumsum(axis=1)
    sells = (-spread[:, ::-1] - BUFFER).cumsum(axis=1)[:, ::-1]
    # A single limit cannot distinguish neighbors with equal clearing prices.
    buys[:, :-1] = np.where(da[:, :-1] < da[:, 1:], buys[:, :-1], -np.inf)
    sells[:, 1:] = np.where(da[:, :-1] < da[:, 1:], sells[:, 1:], -np.inf)
    # For each possible sell cutoff, pair it with the best strictly lower buy cutoff.
    prefix = np.maximum.accumulate(np.column_stack([np.zeros(len(da)), buys]), axis=1)
    pair = prefix[:, :-1] + sells
    row = np.arange(len(da))
    sell_at = pair.argmax(axis=1)
    use_sell = pair[row, sell_at] > prefix[:, -1]
    allowed = np.arange(da.shape[1]) < np.where(use_sell, sell_at, da.shape[1])[:, None]
    buy_at = np.where(allowed, buys, -np.inf).argmax(axis=1)
    use_buy = allowed[row, buy_at] & (buys[row, buy_at] > 0)
    return (np.where(use_buy, da[row, buy_at], -np.inf),
            np.where(use_sell, da[row, sell_at], np.inf))


def _regressor():
    return HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=15, min_samples_leaf=60,
                                         early_stopping=False, random_state=17)


def fit_settlement(train):
    """Fit the pilot settlement model to hourly outcomes that have been released at the gate."""
    return _regressor().fit(features(train), train[SETTLE])


def settlement_limits(model, outlook):
    """Return buy and sell EUR/MWh limits in the row order of the indexed gate outlook."""
    x = features(outlook).reindex(columns=model.feature_names_in_)
    value = model.predict(x)
    return value - BUFFER, value + BUFFER


def build_orders(brief, buy, sell):
    """Build a 1 MW pilot book in brief product order, applying current price, MW and row caps."""
    products = brief["products"]
    if len(set(products)) != len(products):
        raise ValueError("Round brief contains duplicate products")
    caps = brief["order_constraints"]
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    orders = []
    for delivery, bid, ask in zip(products, buy, sell, strict=True):
        if bid >= ask:
            raise ValueError("Overlapping strategy limits")
        for side, limit in (("buy", bid), ("sell", ask)):
            volume = min(1., caps[f"max_{side}_mw_per_product"])
            if not np.isfinite(limit) or volume <= 0 or caps["max_orders_per_side_per_product"] < 1:
                continue
            if (side == "buy" and limit < floor) or (side == "sell" and limit > ceiling):
                continue
            orders.append(Order(delivery, side, np.clip(limit, floor, ceiling), volume))
    return tuple(orders)


def quotes(train, future, policy):
    """Return buy and sell limit vectors in EUR/MWh. Infinite sentinels mean omit the side."""
    spread = train[SETTLE] - train[CLEAR]
    if policy in ("flat", "buy", "sell", "hour"):
        direction = {"flat": 0, "buy": 1, "sell": -1}.get(policy)
        if policy == "hour":
            slots = spread.groupby(train.index.hour).mean()
            direction = np.sign(slots.reindex(future.index.hour).to_numpy())
        buy = np.broadcast_to(np.where(direction > 0, 1200., -np.inf), len(future))
        sell = np.broadcast_to(np.where(direction < 0, -500., np.inf), len(future))
        return buy, sell
    if policy == "settlement":
        return settlement_limits(fit_settlement(train), future)
    x = features(train)
    z = features(future).reindex(columns=x.columns)
    if policy == "analog":
        return analog_quotes(x, z, train[CLEAR].to_numpy(), train[SETTLE].to_numpy())
    if policy == "spread":
        predict = _regressor().fit(x, spread).predict(z)
        return np.where(predict > BUFFER, 1200., -np.inf), np.where(predict < -BUFFER, -500., np.inf)
    raise ValueError(f"Unknown policy {policy}")


def replay(history):
    """Print price-taking P&L at 1 MW per filled hour over two chronological evaluation periods."""
    for start, end in [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]:
        future = history.loc[(history.index >= start) & (history.index < end)]
        gate = pd.Timestamp(start, tz="UTC") - pd.Timedelta(hours=12)
        train = history.loc[history.index + pd.Timedelta(hours=1) <= gate]
        print(f"\n{start} to {end} exclusive, {len(train)} training and {len(future)} scored hours")
        for policy in ("flat", "buy", "sell", "hour", "week", "four_weeks", "spread", "settlement", "analog"):
            if policy in ("week", "four_weeks"):
                # Same UTC hour 7, 14, 21 and 28 days earlier is fully settled by this gate.
                spread = history[SETTLE] - history[CLEAR]
                weeks = 1 if policy == "week" else 4
                lags = [spread.reindex(future.index - pd.Timedelta(weeks=i)).to_numpy()
                        for i in range(1, weeks + 1)]
                direction = np.sign(np.mean(lags, axis=0))
                buy = np.where(direction > 0, 1200., -np.inf)
                sell = np.where(direction < 0, -500., np.inf)
            else:
                buy, sell = quotes(train, future, policy)
            filled = (future[CLEAR] < buy).astype(int) - (future[CLEAR] > sell).astype(int)
            # Apply 5 EUR/MWh adverse movement to eligibility and execution, holding settlement fixed.
            stressed = (future[CLEAR] + 5 < buy).astype(int) - (future[CLEAR] - 5 > sell).astype(int)
            stressed_pnl = (stressed * (future[SETTLE] - future[CLEAR]) - 5 * stressed.abs()).sum()
            daily = (filled * (future[SETTLE] - future[CLEAR])).resample("D").sum()
            months = daily.resample("MS").sum()
            print(f"{policy:12} {daily.sum():10.0f} EUR  {filled.abs().sum():5.0f} MWh  "
                  f"worst day {daily.min():7.0f}  positive days {(daily > 0).sum()}/{len(daily)}  "
                  f"positive months {(months > 0).sum()}/{len(months)}  stressed EUR {stressed_pnl:.0f}")


def main():
    """Replay the verified archive or print a read-only 1 MW candidate book for the open round."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["replay", "preview"])
    parser.add_argument("--policy", choices=["spread", "settlement", "analog"], default="settlement")
    args = parser.parse_args()
    with connect() as client:
        summary = download_history(client, CACHE)
        history = indexed(pd.read_parquet(summary.destination / "prices_hourly")).dropna(subset=[CLEAR, SETTLE])
        if args.mode == "replay":
            replay(history)
            return
        status = client.get_game_status()
        current = status.get("current_round")
        if not current or current["state"] != "open" or str(status["game"]["id"]) != str(summary.game_id):
            raise SystemExit("No open round for this archive")
        brief = client.get_round_brief(current["id"])
    outlook = indexed(pd.DataFrame(brief["outlook"])).loc[brief["products"]]
    train = history.loc[history.index + pd.Timedelta(hours=1) <= brief["simulated_gate_at"]]
    buy, sell = quotes(train, outlook, args.policy)
    print(f"Preview {args.policy}, round {current['id']}, deadline {current['submission_deadline']}")
    for order in build_orders(brief, buy, sell):
        print(f"{order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:g} MW "
              f"limit {order.price_eur_mwh:.4f} EUR/MWh")


if __name__ == "__main__":
    main()
