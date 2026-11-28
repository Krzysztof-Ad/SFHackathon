"""Compare auction policies on organizer history and preview hourly limits from a live brief."""

import argparse
from collections import defaultdict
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


def validate_orders(brief, orders) -> list[Order]:
    """Check product membership and cap finite Order rows by price and remaining MW per side.

    Preserve input priority when a side reaches its row or volume limit. Omit a buy below
    the floor or a sell above the ceiling because clamping it would worsen its limit.
    """
    products = set(brief["products"])
    if len(products) != len(brief["products"]):
        raise ValueError("Round brief contains duplicate products")
    caps = brief["order_constraints"]
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    side_caps = {side: caps[f"max_{side}_mw_per_product"] for side in ("buy", "sell")}
    rows = caps["max_orders_per_side_per_product"]
    if (not np.isfinite([floor, ceiling, *side_caps.values()]).all() or floor > ceiling
            or min(side_caps.values()) < 0 or type(rows) is not int or rows < 0):
        raise ValueError("Invalid price, volume or row constraints")
    used_rows = defaultdict(int)
    used_mw = defaultdict(float)
    accepted = []
    for order in orders:
        # The organizer's Order constructor checks side, timezone, finite price and finite MW.
        if not isinstance(order, Order) or order.delivery_utc not in products:
            raise ValueError("Order must reference a product in the round brief")
        side, price = order.side, order.price_eur_mwh
        if (side == "buy" and price < floor) or (side == "sell" and price > ceiling):
            continue
        key = (order.delivery_utc, side)
        volume = min(order.volume_mw, side_caps[side] - used_mw[key])
        if volume <= 0 or used_rows[key] >= rows:
            continue
        accepted.append(Order(order.delivery_utc, side, min(ceiling, max(floor, price)), volume))
        used_rows[key] += 1
        used_mw[key] += volume
    return accepted


def build_orders(brief, buy, sell):
    """Convert paired EUR/MWh limits to a capped 1 MW book. Infinite research limits omit a side."""
    orders = []
    for delivery, bid, ask in zip(brief["products"], buy, sell, strict=True):
        if bid >= ask:
            raise ValueError("Overlapping strategy limits")
        for side, limit in (("buy", bid), ("sell", ask)):
            if np.isfinite(limit):
                orders.append(Order(delivery, side, limit, 1.0))
    return tuple(validate_orders(brief, orders))


def plan_orders(model, brief) -> list[Order]:
    """Return the settlement pilot's complete capped book from a fitted model and gate outlook."""
    outlook = indexed(pd.DataFrame(brief["outlook"])).loc[brief["products"]]
    buy, sell = settlement_limits(model, outlook)
    if not np.isfinite(buy).all() or not np.isfinite(sell).all():
        raise ValueError("Settlement model returned a nonfinite limit")
    return list(build_orders(brief, buy, sell))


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


def _replay_fills(orders, clearing):
    """Return signed hourly MWh at historical clearing and under the €5/MWh adverse shift."""
    frame = pd.DataFrame(
        [(o.delivery_utc, o.side == "buy", o.price_eur_mwh, o.volume_mw) for o in orders],
        columns=["delivery", "buy", "limit", "mw"],
    )
    if frame.empty:
        zero = pd.Series(0.0, index=clearing.index)
        return zero, zero.copy()
    frame = frame.set_index("delivery")
    sign = np.where(frame["buy"], 1, -1)
    edge = sign * (frame["limit"] - clearing.reindex(frame.index).to_numpy())
    signed_mwh = sign * frame["mw"]  # One UTC product lasts one hour.
    filled = signed_mwh.where(edge > 0, 0.).groupby(level=0).sum()
    stressed = signed_mwh.where(edge > 5, 0.).groupby(level=0).sum()
    return filled.reindex(clearing.index, fill_value=0.), stressed.reindex(clearing.index, fill_value=0.)


def replay(history):
    """Plan hourly orders from archived gate outlooks and score only hours with released outcomes."""
    # Historical replay uses the opening brief's caps and all available gate rows, including
    # the twelve products on the archive's final afternoon that do not yet have settlements.
    caps = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
                max_buy_mw_per_product=20., max_sell_mw_per_product=20.)
    outlook = history.filter(regex=r"^(load|solar|wind)_forecaster_|^thermal_announced_mw$")
    labels = history.dropna(subset=[CLEAR, SETTLE])
    for start, end in [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]:
        future = labels.loc[(labels.index >= start) & (labels.index < end)]
        period = outlook.loc[(outlook.index >= start) & (outlook.index < end)]
        market = {"products": period.index, "order_constraints": caps}
        briefs = [
            {"products": day.index, "outlook": day.reset_index().to_dict("records"), "order_constraints": caps}
            for _, day in period.groupby(period.index.normalize())
        ]
        gate = pd.Timestamp(start, tz="UTC") - pd.Timedelta(hours=12)
        train = labels.loc[labels.index + pd.Timedelta(hours=1) <= gate]
        print(f"\n{start} to {end} exclusive, {len(train)} training and {len(future)} scored hours")
        for policy in ("flat", "buy", "sell", "hour", "week", "four_weeks", "spread", "settlement", "analog"):
            if policy == "settlement":
                model = fit_settlement(train)
                orders = [order for brief in briefs for order in plan_orders(model, brief)]
            elif policy in ("week", "four_weeks"):
                spread = labels[SETTLE] - labels[CLEAR]
                weeks = 1 if policy == "week" else 4
                lags = [spread.reindex(period.index - pd.Timedelta(weeks=i)).to_numpy()
                        for i in range(1, weeks + 1)]
                direction = np.sign(np.mean(lags, axis=0))
                buy = np.where(direction > 0, 1200., -np.inf)
                sell = np.where(direction < 0, -500., np.inf)
                orders = build_orders(market, buy, sell)
            else:
                orders = build_orders(market, *quotes(train, period, policy))
            filled, stressed = _replay_fills(orders, future[CLEAR])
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
        history = indexed(pd.read_parquet(summary.destination / "prices_hourly"))
        if args.mode == "replay":
            replay(history)
            return
        status = client.get_game_status()
        current = status.get("current_round")
        if not current or current["state"] != "open" or str(status["game"]["id"]) != str(summary.game_id):
            raise SystemExit("No open round for this archive")
        brief = client.get_round_brief(current["id"])
    train = history.loc[history.index + pd.Timedelta(hours=1) <= brief["simulated_gate_at"]].dropna(subset=[CLEAR, SETTLE])
    if args.policy == "settlement":
        orders = plan_orders(fit_settlement(train), brief)
    else:
        outlook = indexed(pd.DataFrame(brief["outlook"])).loc[brief["products"]]
        orders = build_orders(brief, *quotes(train, outlook, args.policy))
    print(f"Preview {args.policy}, round {current['id']}, deadline {current['submission_deadline']}")
    for order in orders:
        print(f"{order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:g} MW "
              f"limit {order.price_eur_mwh:.4f} EUR/MWh")


if __name__ == "__main__":
    main()
