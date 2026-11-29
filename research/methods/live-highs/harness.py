"""Exact counterfactual replay of alternative books against released live auction curves.

Build once:   python harness.py build        (reads the ledger and cached curves, writes DATA)
Use:          from harness import load, evaluate, native_book, ladder_book, summarize

`load()` returns (hours, residual). `hours` has one row per delivery hour of native 60 MW V3 days, with the
accepted V3 center `fair`, official clearing `da`, settlement `settle`, native fills and gate-visible columns.
`residual[i]` is (price grid, cumulative supply, cumulative demand) for hours.iloc[i] with our accepted
orders removed, so any alternative book can be re-cleared against the rivals' actual orders.
Rival orders are held fixed. Settlement feedback moves settlement against our change in net position.
"""
import json
import pickle
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

STATE = Path.home() / ".local/state/sfhackathon"
LEDGER = STATE / "live/ledger.sqlite3"
WORK = STATE / "research/live-highs"
CURVES = WORK / "curves"
DATA = WORK / "dataset.pkl"
FEEDBACK = 0.01843  # EUR/MWh settlement move against each net MW (team's earlier estimate)
NATIVE_OFFSETS = 4.5 + 30.5 * np.linspace(0.0, 1.0, 10) ** 1.35


def overlay(curve, bid, buy, ask, sell):
    """Add our buy (bid, MW) and sell (ask, MW) rungs to a residual curve on a shared price grid."""
    prices, supply, demand = curve
    grid = np.union1d(prices, np.r_[bid, ask])
    s = np.r_[0.0, supply][np.searchsorted(prices, grid, side="right")]
    d = np.r_[demand, 0.0][np.searchsorted(prices, grid, side="left")]
    if len(ask):
        s = s + (grid[:, None] >= ask) @ sell
    if len(bid):
        d = d + (grid[:, None] <= bid) @ buy
    return grid, s, d


def clear(curve, bid, buy, ask, sell):
    """Re-clear one hour with our rungs. Returns (clearing price, our filled buy MW, our filled sell MW).

    Fully fills rungs strictly better than the clearing price. A rung exactly at the clearing price
    receives the queue lower bound, which is exact when no rival order shares that price.
    """
    bid, buy, ask, sell = (np.asarray(a, dtype=float) for a in (bid, buy, ask, sell))
    keep_b, keep_s = buy > 0, sell > 0
    bid, buy, ask, sell = np.round(bid[keep_b], 4), buy[keep_b], np.round(ask[keep_s], 4), sell[keep_s]
    grid, s, d = overlay(curve, bid, buy, ask, sell)
    d_above = np.r_[d[1:], 0.0]
    ix = int(np.argmax(s + 1e-8 >= d_above))
    price = grid[ix]
    cleared = min(s[ix], d[ix])
    fills = []
    for limits, vol, ahead_mkt, here_mkt, sign in (
        (bid, buy, d_above[ix], d[ix], 1.0),
        (ask, sell, s[ix - 1] if ix else 0.0, s[ix], -1.0),
    ):
        ahead = vol[sign * (limits - price) > 0].sum()
        tied = vol[limits == price].sum()
        market_tied = here_mkt - ahead_mkt
        remaining = np.clip(cleared - ahead_mkt, 0.0, market_tied)
        fills.append(float(ahead + np.clip(remaining - (market_tied - tied), 0.0, tied)))
    return float(price), fills[0], fills[1]


def remove_book(curve, bid, buy, ask, sell):
    """Strip our accepted rungs from a released curve. Raises if a limit is missing from the grid."""
    grid, supply, demand = curve
    s_steps = np.diff(supply, prepend=0.0)
    d_steps = -np.diff(demand, append=0.0)
    for steps, prices, volumes in ((s_steps, ask, sell), (d_steps, bid, buy)):
        idx = np.searchsorted(grid, prices)
        if (idx >= len(grid)).any() or not np.allclose(grid[idx], prices, atol=1e-6):
            raise ValueError("accepted limit absent from released curve")
        np.add.at(steps, idx, -volumes)
        if steps.min() < -0.003:
            raise ValueError("negative rival step after removal")
        steps[steps < 0] = 0.0
    keep = (s_steps > 0.0005) | (d_steps > 0.0005)
    return grid[keep], s_steps.cumsum()[keep], d_steps[::-1].cumsum()[::-1][keep]


def build():
    """Assemble hours and residual curves for every released native 60 MW day and verify parity."""
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    market = pd.read_sql("SELECT * FROM live_market ORDER BY delivery_utc", db)
    market["delivery_utc"] = pd.to_datetime(market.delivery_utc, utc=True)
    market = market.set_index("delivery_utc")
    outlook = pd.DataFrame([json.loads(j) for j in market.outlook_json], index=market.index).drop(
        columns=["delivery_utc"], errors="ignore")
    rows, residual, bad = [], [], 0
    query = ("SELECT r.round_id, s.data FROM rounds r JOIN results s USING(round_id) "
             "WHERE s.complete=1 AND s.data IS NOT NULL ORDER BY r.rowid")
    for round_id, data in db.execute(query):
        res = json.loads(data)
        if res.get("voided_by") or not res.get("orders"):
            continue
        orders = pd.DataFrame(res["orders"])
        orders["delivery_utc"] = pd.to_datetime(orders.delivery_utc, utc=True)
        day = orders.delivery_utc.iloc[0].date().isoformat()
        path = CURVES / f"{day}.parquet"
        if not path.exists():
            continue
        curves = pd.read_parquet(path)
        curves["delivery_utc"] = pd.to_datetime(curves.delivery_utc, utc=True)
        for delivery, g in orders.groupby("delivery_utc", sort=True):
            b, s = g[g.side == "buy"], g[g.side == "sell"]
            if len(b) != 10 or len(s) != 10:
                continue
            c = curves[curves.delivery_utc == delivery].sort_values("price")
            if c.empty:
                continue
            curve = (c.price.to_numpy().round(4), c.supply.to_numpy(float), c.demand.to_numpy(float))
            bid, ask = b.price_eur_mwh.to_numpy().round(4), s.price_eur_mwh.to_numpy().round(4)
            buy, sell = b.volume_mw.to_numpy(float), s.volume_mw.to_numpy(float)
            da = float(g.day_ahead_price_eur_mwh.iloc[0])
            try:
                # Combine duplicate limits before removal.
                ub, ib = np.unique(bid, return_inverse=True)
                ua, ia = np.unique(ask, return_inverse=True)
                res_curve = remove_book(curve, ub, np.bincount(ib, buy), ua, np.bincount(ia, sell))
                price, fb, fs = clear(res_curve, bid, buy, ask, sell)
                ok = abs(price - da) < 2e-4 and abs(fb - b.filled_mw.sum()) < 0.01 and abs(fs - s.filled_mw.sum()) < 0.01
            except ValueError:
                ok = False
            if not ok:
                bad += 1
                continue
            rows.append(dict(
                delivery_utc=delivery, round_id=round_id, fair=(bid.max() + ask.min()) / 2,
                half_width=(ask.min() - bid.max()) / 2, cap=buy.sum(), da=da,
                settle=float(g.realised_price_eur_mwh.iloc[0]), fill_buy=float(b.filled_mw.sum()),
                fill_sell=float(s.filled_mw.sum()), pnl=float(g.pnl_eur.sum()),
                native_bid=np.sort(bid)[::-1], native_ask=np.sort(ask),
            ))
            residual.append(res_curve)
    hours = pd.DataFrame(rows).set_index("delivery_utc")
    hours["net"] = hours.fill_buy - hours.fill_sell
    hours["spread"] = hours.settle - hours.da
    hours = hours.join(outlook, how="left")
    for col in ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"):
        hours[f"real_{col}"] = market[col].reindex(hours.index)
    with DATA.open("wb") as out:
        pickle.dump((hours, residual, market[["day_ahead", "settlement", "realised_available", "demand_mw",
                                              "wind_mw", "solar_mw", "thermal_available_mw"]].join(outlook)), out, protocol=5)
    print(f"hours={len(hours)} days={hours.index.normalize().nunique()} parity_failures={bad} "
          f"native_pnl={hours.pnl.sum():,.0f}")


def load():
    """Return (hours, residual curves, full live market frame incl. the 20 MW phase for lag features)."""
    with DATA.open("rb") as src:
        return pickle.load(src)


def native_book(hours, scale=1.0):
    """Return the accepted V3 ladder as (bid, buy, ask, sell) arrays of shape (hours, 10); scale multiplies MW."""
    bid = np.vstack(hours.native_bid.to_numpy())
    ask = np.vstack(hours.native_ask.to_numpy())
    mw = np.full_like(bid, hours.cap.iloc[0] / 10 * scale)
    return bid, mw, ask, mw.copy()


def ladder_book(center, buy_offsets, buy_mw, sell_offsets, sell_mw):
    """Build per-hour rungs from a center (per hour) and offsets/MW that are per-rung or per-hour-per-rung."""
    center = np.asarray(center, float)[:, None]
    shape = (len(center), np.shape(buy_offsets)[-1])
    bid = center - np.broadcast_to(buy_offsets, shape)
    ask = center + np.broadcast_to(sell_offsets, (len(center), np.shape(sell_offsets)[-1]))
    return (bid, np.broadcast_to(buy_mw, bid.shape).astype(float),
            ask, np.broadcast_to(sell_mw, ask.shape).astype(float))


def evaluate(hours, residual, book, feedback=FEEDBACK, native_scale=1.0):
    """Re-clear a book for every hour. Returns hours-indexed frame: price, buy, sell, net, gross, pnl.

    `pnl` moves each hour's settlement against the change in net MW relative to the native position
    scaled by `native_scale` (feedback EUR/MWh per MW). `gross` uses published settlement unchanged.
    """
    bid, buy, ask, sell = book
    out = np.empty((len(hours), 3))
    for i in range(len(hours)):
        out[i] = clear(residual[i], bid[i], buy[i], ask[i], sell[i])
    res = pd.DataFrame(out, index=hours.index, columns=["price", "buy", "sell"])
    res["net"] = res.buy - res.sell
    res["gross"] = res.net * (hours.settle - res.price)
    settle = hours.settle - feedback * (res.net - hours.net * native_scale)
    res["pnl"] = res.net * (settle - res.price)
    return res


def summarize(hours, res, base=None, label=""):
    """Print total P&L, regime split by daily mean published spread and the paired daily edge over `base`."""
    day = hours.index.normalize()
    daily = res.pnl.groupby(day).sum()
    spread = hours.spread.groupby(day).mean()
    regime = pd.cut(spread, [-1e9, -30, -10, 10, 30, 1e9], labels=["<-30", "-30..-10", "-10..10", "10..30", ">30"])
    parts = daily.groupby(regime, observed=True).sum()
    line = (f"{label:28} pnl {daily.sum():>11,.0f} gross {res.gross.sum():>11,.0f} |net| {res.net.abs().mean():5.1f} "
            f"net {res.net.mean():+5.1f} | " + " ".join(f"{k}:{v:>9,.0f}" for k, v in parts.items()))
    if base is not None:
        diff = daily - base.pnl.groupby(day).sum()
        t = diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if diff.std() > 0 else 0.0
        halves = np.array_split(diff, 4)
        line += f" | d {diff.sum():>+10,.0f} t {t:+.2f} q " + "/".join(f"{h.sum():+,.0f}" for h in halves)
    print(line)
    return daily


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
