"""Auction strategy with commodity-aware settlement forecasting, brief-driven sizing and laddering."""

import argparse
from collections import defaultdict
import math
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
COMMODITIES = ("gas", "coal", "co2")
BUFFER = 5.0  # EUR/MWh minimum edge margin around predicted settlement.
LADDER_SPAN = 30.0  # EUR/MWh additional spread across multi-row ladders (phases with >1 row/side).
LADDER_POWER = 1.35  # Concentrate ladder rungs closer to BUFFER while reserving tail capacity.
MAX_LADDER_RUNGS = 10
MIN_ORDER_MW = 0.001  # 1 kW API volume resolution.


def indexed(frame: pd.DataFrame) -> pd.DataFrame:
    """Sort one row per delivery hour on a unique UTC timestamp."""
    frame = frame.set_index("delivery_utc", verify_integrity=True).sort_index()
    frame.index = pd.to_datetime(frame.index, utc=True)
    return frame


def load_commodities(archive_dir: Path) -> pd.DataFrame:
    """Build daily point-in-time prompt commodity prices (gas, coal, co2) known by each day's noon UTC gate.

    Returns a DataFrame indexed by UTC-midnight delivery_date with columns ('gas', 'coal', 'co2').
    """
    path = archive_dir / "commodity_quotes"
    if not path.exists():
        return pd.DataFrame(columns=list(COMMODITIES))
    quotes = pd.read_parquet(path)
    if quotes.empty:
        return pd.DataFrame(columns=list(COMMODITIES))
    quotes["trade_date"] = pd.to_datetime(quotes["trade_date"], utc=True)
    quotes["delivery_date"] = pd.to_datetime(quotes["delivery_date"], utc=True).dt.normalize()
    gate = quotes["delivery_date"] - pd.Timedelta(hours=12)
    eligible = quotes.loc[quotes["trade_date"] <= gate].sort_values("trade_date")
    daily = eligible.groupby(["delivery_date", "commodity"])["price"].last().unstack()
    for name in COMMODITIES:
        if name not in daily.columns:
            daily[name] = np.nan
    return daily[list(COMMODITIES)].sort_index()


def attach_commodities(frame: pd.DataFrame, daily_commodities: pd.DataFrame | None) -> pd.DataFrame:
    """Attach daily prompt gas, coal and CO2 prices to an hourly delivery-indexed DataFrame.

    Missing maturities carry forward the latest known prior delivery day's quote.
    """
    out = frame.copy()
    if daily_commodities is None or daily_commodities.empty:
        for name in COMMODITIES:
            if name not in out.columns:
                out[name] = np.nan
        return out
    days = out.index.normalize()
    aligned = daily_commodities.sort_index()
    aligned = aligned[~aligned.index.duplicated(keep="last")].ffill()
    union_idx = aligned.index.union(days.unique()).sort_values()
    filled = aligned.reindex(union_idx).ffill().bfill()
    for name in COMMODITIES:
        if name in filled.columns:
            out[name] = filled[name].loc[days].to_numpy(dtype=float)
        elif name not in out.columns:
            out[name] = np.nan
    return out


def _provider_columns(frame: pd.DataFrame, source: str) -> list[str]:
    """Return all forecast-provider columns for load, wind or solar without hardcoding provider names."""
    prefix = f"{source}_"
    excluded = {f"{source}_mw", f"{source}_installed_mw", f"{source}_std", f"{source}_cf"}
    return sorted(
        col for col in frame.columns
        if col.startswith(prefix) and col not in excluded and not col.endswith("_installed_mw")
    )


def features(frame: pd.DataFrame) -> pd.DataFrame:
    """Build strictly gate-aligned model features from hourly outlook and commodity prices."""
    hour = frame.index.hour
    doy = frame.index.dayofyear
    x = pd.DataFrame(index=frame.index)
    x["hour"] = hour.astype(float)
    x["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    x["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    x["dayofweek"] = frame.index.dayofweek.astype(float)
    x["weekend"] = (frame.index.dayofweek >= 5).astype(float)
    x["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    x["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)

    for source in ("load", "wind", "solar"):
        cols = _provider_columns(frame, source)
        if cols:
            providers = frame[cols].astype(float)
            x[source] = providers.mean(axis=1)
            x[f"{source}_std"] = providers.std(axis=1)
            for name in cols:
                x[name] = providers[name] - x[source]
        else:
            x[source] = np.nan
            x[f"{source}_std"] = np.nan

    x["residual_load"] = x["load"] - x["wind"] - x["solar"]
    thermal = frame["thermal_announced_mw"].astype(float) if "thermal_announced_mw" in frame else np.nan
    x["thermal"] = thermal
    x["thermal_margin"] = x["thermal"] - x["residual_load"]
    x["res_load_ratio"] = x["residual_load"] / np.clip(x["thermal"], 1.0, None)

    if "solar_installed_mw" in frame:
        x["solar_cf"] = x["solar"] / np.clip(frame["solar_installed_mw"].astype(float), 1.0, None)
    if "wind_installed_mw" in frame:
        x["wind_cf"] = x["wind"] / np.clip(frame["wind_installed_mw"].astype(float), 1.0, None)

    for name in COMMODITIES:
        x[name] = frame[name].astype(float) if name in frame else np.nan
    # Approximate clean thermal short-run marginal costs (EUR/MWh electric).
    x["gas_mc"] = x["gas"] / 0.55 + 0.37 * x["co2"]
    x["coal_mc"] = x["coal"] / 0.38 + 0.90 * x["co2"]
    return x


def analog_quotes(x, z, clearing, settlement):
    """Choose non-crossing EUR/MWh limits from 160 similar training hours per forecast row."""
    medians = x.median().fillna(0)
    scaler = RobustScaler().fit(x.fillna(medians))
    neighbors = NearestNeighbors(n_neighbors=160).fit(scaler.transform(x.fillna(medians)))
    idx = neighbors.kneighbors(scaler.transform(z.fillna(medians)), return_distance=False)
    da = clearing[idx]
    spread = settlement[idx] - da
    order = da.argsort(axis=1)
    da = np.take_along_axis(da, order, axis=1)
    spread = np.take_along_axis(spread, order, axis=1)
    buys = (spread - BUFFER).cumsum(axis=1)
    sells = (-spread[:, ::-1] - BUFFER).cumsum(axis=1)[:, ::-1]
    buys[:, :-1] = np.where(da[:, :-1] < da[:, 1:], buys[:, :-1], -np.inf)
    sells[:, 1:] = np.where(da[:, :-1] < da[:, 1:], sells[:, 1:], -np.inf)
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


def _regressor() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=150,
        max_leaf_nodes=20,
        min_samples_leaf=50,
        early_stopping=False,
        random_state=17,
    )


def _sample_weights(train: pd.DataFrame) -> np.ndarray:
    """Upweight recent observations and live rounds so the model adapts smoothly to regime shifts."""
    if len(train) == 0:
        return np.array([], dtype=float)
    age_days = (train.index.max() - train.index).total_seconds() / 86400.0
    # Mild recency decay (180-day half-life) keeps full seasonal coverage while emphasizing current regime.
    weights = 0.5 ** (np.asarray(age_days, dtype=float) / 180.0)
    if "is_live" in train.columns:
        live_mask = train["is_live"].fillna(False).to_numpy(dtype=bool)
        weights = np.where(live_mask, weights * 3.0, weights)
    return weights


def fit_settlement(train: pd.DataFrame) -> HistGradientBoostingRegressor:
    """Fit the settlement model to released hourly outcomes available at the gate."""
    x = features(train)
    y = train[SETTLE].astype(float)
    return _regressor().fit(x, y, sample_weight=_sample_weights(train))


def predict_settlement(model: HistGradientBoostingRegressor, outlook: pd.DataFrame) -> np.ndarray:
    """Predict hourly realised settlement price in EUR/MWh in the row order of outlook."""
    x = features(outlook).reindex(columns=model.feature_names_in_)
    return model.predict(x)


def settlement_limits(model: HistGradientBoostingRegressor, outlook: pd.DataFrame):
    """Return paired single-rung buy and sell EUR/MWh limits in the row order of outlook."""
    value = predict_settlement(model, outlook)
    return value - BUFFER, value + BUFFER


def validate_orders(brief: dict, orders) -> list[Order]:
    """Validate orders against brief constraints using integer-kW volume accounting and 0.0001 EUR rounding.

    Preserves input priority when a side reaches its row or MW cap. Omits buys below the floor,
    sells above the ceiling, or dust volumes under 1 kW (0.001 MW).
    """
    products = set(brief["products"])
    if len(products) != len(brief["products"]):
        raise ValueError("Round brief contains duplicate products")
    caps = brief["order_constraints"]
    floor, ceiling = float(caps["price_floor_eur_mwh"]), float(caps["price_cap_eur_mwh"])
    side_caps_kw = {
        side: int(math.floor(float(caps[f"max_{side}_mw_per_product"]) * 1000.0 + 1e-9))
        for side in ("buy", "sell")
    }
    rows = caps["max_orders_per_side_per_product"]
    if (not np.isfinite([floor, ceiling, caps["max_buy_mw_per_product"], caps["max_sell_mw_per_product"]]).all()
            or floor > ceiling or min(side_caps_kw.values()) < 0 or type(rows) is not int or rows < 0):
        raise ValueError("Invalid price, volume or row constraints")

    used_rows: dict[tuple, int] = defaultdict(int)
    used_kw: dict[tuple, int] = defaultdict(int)
    accepted: list[Order] = []
    for order in orders:
        if not isinstance(order, Order) or order.delivery_utc not in products:
            raise ValueError("Order must reference a product in the round brief")
        side = order.side
        price = round(float(order.price_eur_mwh), 4)
        if not math.isfinite(price):
            continue
        if (side == "buy" and price < floor) or (side == "sell" and price > ceiling):
            continue
        key = (order.delivery_utc, side)
        if used_rows[key] >= rows:
            continue
        req_kw = int(math.floor(float(order.volume_mw) * 1000.0 + 1e-9))
        rem_kw = side_caps_kw[side] - used_kw[key]
        alloc_kw = min(req_kw, rem_kw)
        if alloc_kw < 1:
            continue
        clamped_price = round(min(ceiling, max(floor, price)), 4)
        accepted.append(Order(order.delivery_utc, side, clamped_price, alloc_kw / 1000.0))
        used_rows[key] += 1
        used_kw[key] += alloc_kw
    return accepted


def _ladder_offsets(n_rungs: int, buffer: float = BUFFER, span: float = LADDER_SPAN) -> np.ndarray:
    """Return monotonically increasing EUR/MWh offsets from predicted settlement for n_rungs."""
    if n_rungs <= 1:
        return np.array([buffer], dtype=float)
    grid = np.linspace(0.0, 1.0, n_rungs) ** LADDER_POWER
    return buffer + span * grid


def _split_cap_mw(cap_mw: float, n_rungs: int) -> list[float]:
    """Split a side's MW cap across n_rungs in exact kW increments so the sum never exceeds cap_mw."""
    total_kw = int(math.floor(cap_mw * 1000.0 + 1e-9))
    if total_kw <= 0 or n_rungs <= 0:
        return []
    n_rungs = min(n_rungs, total_kw)
    base, extra = divmod(total_kw, n_rungs)
    return [(base + (1 if i < extra else 0)) / 1000.0 for i in range(n_rungs)]


def build_ladder_orders(
    brief: dict,
    fair_values: np.ndarray,
    *,
    cap_fraction: float = 1.0,
    buffer: float = BUFFER,
) -> tuple[Order, ...]:
    """Build brief-driven two-sided orders using the round's full MW and row limits.

    When max_orders_per_side_per_product == 1, quotes a single order per side at fair ± buffer
    sized to cap_fraction * side_cap. When multiple rows are allowed (e.g. 10 rows at 60/180 MW),
    distributes the cap across an elastic price ladder from buffer out to buffer + LADDER_SPAN.
    """
    caps = brief["order_constraints"]
    max_rows = min(int(caps["max_orders_per_side_per_product"]), MAX_LADDER_RUNGS)
    if max_rows <= 0:
        return ()
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    offsets = _ladder_offsets(max_rows, buffer=buffer)
    buy_vols = _split_cap_mw(buy_cap, len(offsets))
    sell_vols = _split_cap_mw(sell_cap, len(offsets))

    orders: list[Order] = []
    for delivery, fair in zip(brief["products"], fair_values, strict=True):
        if not np.isfinite(fair):
            continue
        for offset, vol in zip(offsets, buy_vols):
            if vol >= MIN_ORDER_MW:
                orders.append(Order(delivery, "buy", float(fair - offset), vol))
        for offset, vol in zip(offsets, sell_vols):
            if vol >= MIN_ORDER_MW:
                orders.append(Order(delivery, "sell", float(fair + offset), vol))
    return tuple(validate_orders(brief, orders))


def build_orders(brief: dict, buy, sell, *, volume_mw: float | None = None) -> tuple[Order, ...]:
    """Convert paired EUR/MWh limits to a capped book. Uses the brief's per-side MW caps by default."""
    caps = brief["order_constraints"]
    buy_vol = float(caps["max_buy_mw_per_product"]) if volume_mw is None else float(volume_mw)
    sell_vol = float(caps["max_sell_mw_per_product"]) if volume_mw is None else float(volume_mw)
    orders: list[Order] = []
    for delivery, bid, ask in zip(brief["products"], buy, sell, strict=True):
        if np.isfinite(bid) and np.isfinite(ask) and bid >= ask:
            raise ValueError("Overlapping strategy limits")
        if np.isfinite(bid) and buy_vol >= MIN_ORDER_MW:
            orders.append(Order(delivery, "buy", float(bid), buy_vol))
        if np.isfinite(ask) and sell_vol >= MIN_ORDER_MW:
            orders.append(Order(delivery, "sell", float(ask), sell_vol))
    return tuple(validate_orders(brief, orders))


def plan_orders(
    model: HistGradientBoostingRegressor,
    brief: dict,
    commodities: pd.DataFrame | None = None,
    *,
    cap_fraction: float = 1.0,
) -> list[Order]:
    """Build the complete validated book from a fitted settlement model, brief and commodity curves."""
    outlook = indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"])
    outlook = attach_commodities(outlook, commodities)
    fair = predict_settlement(model, outlook)
    return list(build_ladder_orders(brief, fair, cap_fraction=cap_fraction))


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
        predict = _regressor().fit(x, spread, sample_weight=_sample_weights(train)).predict(z)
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
    signed_mwh = sign * frame["mw"]
    filled = signed_mwh.where(edge > 0, 0.).groupby(level=0).sum()
    stressed = signed_mwh.where(edge > 5, 0.).groupby(level=0).sum()
    return filled.reindex(clearing.index, fill_value=0.), stressed.reindex(clearing.index, fill_value=0.)


def replay(history: pd.DataFrame, commodities: pd.DataFrame | None = None):
    """Replay archived gate outlooks with commodities and score hours with released outcomes."""
    # Show both 1 MW normalized comparison and Phase-2 (20 MW) / Phase-3 (60 MW, 10-rung ladder).
    history = attach_commodities(history, commodities)
    caps_1mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
                    max_buy_mw_per_product=1., max_sell_mw_per_product=1.)
    caps_20mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
                     max_buy_mw_per_product=20., max_sell_mw_per_product=20.)
    caps_60mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=10,
                     max_buy_mw_per_product=60., max_sell_mw_per_product=60.)
    outlook_cols = [
        c for c in history.columns
        if c.startswith(("load_", "wind_", "solar_")) and c not in {"load_mw", "wind_mw", "solar_mw"}
        or c in {"thermal_announced_mw", *COMMODITIES}
    ]
    outlook = history[outlook_cols]
    labels = history.dropna(subset=[CLEAR, SETTLE])
    for start, end in [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]:
        future = labels.loc[(labels.index >= start) & (labels.index < end)]
        period = outlook.loc[(outlook.index >= start) & (outlook.index < end)]
        market_1mw = {"products": period.index, "order_constraints": caps_1mw}
        briefs_20 = [
            {"products": day.index, "outlook": day.reset_index().to_dict("records"), "order_constraints": caps_20mw}
            for _, day in period.groupby(period.index.normalize())
        ]
        briefs_60 = [
            {"products": day.index, "outlook": day.reset_index().to_dict("records"), "order_constraints": caps_60mw}
            for _, day in period.groupby(period.index.normalize())
        ]
        gate = pd.Timestamp(start, tz="UTC") - pd.Timedelta(hours=12)
        train = labels.loc[labels.index + pd.Timedelta(hours=1) <= gate]
        print(f"\n{start} to {end} exclusive, {len(train)} training and {len(future)} scored hours")
        model = fit_settlement(train)
        for name, orders in [
            ("settle_1mw", build_orders(market_1mw, *settlement_limits(model, period), volume_mw=1.0)),
            ("settle_20mw", [o for b in briefs_20 for o in plan_orders(model, b, commodities)]),
            ("ladder_60mw", [o for b in briefs_60 for o in plan_orders(model, b, commodities)]),
            ("spread_1mw", build_orders(market_1mw, *quotes(train, period, "spread"), volume_mw=1.0)),
        ]:
            filled, stressed = _replay_fills(orders, future[CLEAR])
            stressed_pnl = (stressed * (future[SETTLE] - future[CLEAR]) - 5 * stressed.abs()).sum()
            daily = (filled * (future[SETTLE] - future[CLEAR])).resample("D").sum()
            months = daily.resample("MS").sum()
            print(f"{name:12} {daily.sum():11.0f} EUR  {filled.abs().sum():7.0f} MWh  "
                  f"worst day {daily.min():8.0f}  pos days {(daily > 0).sum()}/{len(daily)}  "
                  f"pos mos {(months > 0).sum()}/{len(months)}  stressed {stressed_pnl:10.0f}")


def _fetch_live_commodities(client, base_commodities: pd.DataFrame) -> pd.DataFrame:
    """Overlay latest live gas, coal and CO2 curves onto historical prompt quotes."""
    merged = base_commodities.copy()
    for name in COMMODITIES:
        try:
            curve = client.get_commodity_curve(name)
        except Exception:
            continue
        rows = curve.get("rows") or []
        if not rows:
            continue
        series = pd.Series(
            {pd.Timestamp(row["delivery_date"], tz="UTC").normalize(): float(row["price"]) for row in rows}
        )
        merged = merged.reindex(merged.index.union(series.index).sort_values())
        merged.loc[series.index, name] = series
    return merged


def main():
    """Replay the verified archive or print a read-only candidate book for the open round."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["replay", "preview"])
    parser.add_argument("--policy", choices=["spread", "settlement", "analog"], default="settlement")
    args = parser.parse_args()
    with connect() as client:
        summary = download_history(client, CACHE)
        history = indexed(pd.read_parquet(summary.destination / "prices_hourly"))
        commodities = load_commodities(summary.destination)
        if args.mode == "replay":
            replay(history, commodities)
            return
        status = client.get_game_status()
        current = status.get("current_round")
        if not current or current["state"] != "open" or str(status["game"]["id"]) != str(summary.game_id):
            raise SystemExit("No open round for this archive")
        brief = client.get_round_brief(current["id"])
        commodities = _fetch_live_commodities(client, commodities)
    train = attach_commodities(
        history.loc[history.index + pd.Timedelta(hours=1) <= brief["simulated_gate_at"]].dropna(subset=[CLEAR, SETTLE]),
        commodities,
    )
    if args.policy == "settlement":
        orders = plan_orders(fit_settlement(train), brief, commodities)
    else:
        outlook = attach_commodities(indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"]), commodities)
        orders = build_orders(brief, *quotes(train, outlook, args.policy))
    print(f"Preview {args.policy}, round {current['id']}, deadline {current['submission_deadline']}, "
          f"{len(orders)} orders, caps={brief['order_constraints']}")
    for order in orders:
        print(f"{order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:g} MW "
              f"limit {order.price_eur_mwh:.4f} EUR/MWh")


if __name__ == "__main__":
    main()
