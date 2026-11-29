"""Frozen offline comparison. Run validation, holdout, then live from the repository root."""

import argparse
import importlib
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from sfhackathon.fresh_market_auction import clear_book
from sfhackathon.fresh_market_data import (HISTORY, LABELS, LEDGER, forecast_revisions,
                                         gate_features, historical_panel, live_panel)

HERE = Path(__file__).resolve().parent
SNAPS = HERE / "snapshots"
RESULTS = HERE / "results"
MODELS = ["revision", "conditional", "analog"]
COLS = ["buy_limit", "buy_fraction", "sell_limit", "sell_fraction"]
PERIODS = {"validation": ("2024-04-19", "2024-10-01"),
           "holdout": ("2024-10-01", "2024-12-31"),
           "live": ("2025-01-01", "2025-03-22")}


def revisions():
    """Build opening revision features from the raw archive, one monthly file at a time."""
    return pd.concat([forecast_revisions(pd.read_parquet(p)) for p in sorted((HISTORY / "forecasts").glob("*.parquet"))]).sort_index()


def snapshot_stack(prefix):
    """Read downloaded daily files or the corresponding consolidated research snapshot."""
    packed = SNAPS / f"{prefix}.parquet"
    frames = [pd.read_parquet(packed)] if packed.exists() else []
    frames.extend(pd.read_parquet(p) for p in sorted(SNAPS.glob(f"{prefix}-*.parquet")))
    return pd.concat(frames, ignore_index=True).drop_duplicates() if frames else pd.DataFrame()


def panels(stage, data=None):
    """Assemble gate features and labels on the UTC delivery grid, with live archives frozen once."""
    history = historical_panel()
    rev = revisions()
    if stage not in {"live", "forward"}:
        return gate_features(history).join(rev), history[LABELS]
    if data is None:
        data = pd.read_parquet(SNAPS / "live_market.parquet") if (SNAPS / "live_market.parquet").exists() else live_panel()
    frame = pd.concat([history.loc[history.index < data.index.min()], data]).sort_index()
    raw = snapshot_stack("quotes")
    if not raw.empty:
        good = raw[raw.trade_date <= raw.delivery_date - pd.Timedelta(hours=12)]
        latest = good.sort_values("trade_date").drop_duplicates(["delivery_date", "commodity"], keep="last")
        quotes = latest.pivot(index="delivery_date", columns="commodity", values="price")
        for commodity in quotes:
            v = pd.Series(quotes[commodity].reindex(frame.index.normalize()).values, index=frame.index)
            frame[commodity] = v.combine_first(frame[commodity])
    live_rev = snapshot_stack("forecasts").set_index("delivery_utc")
    rev = pd.concat([rev,live_rev]).sort_index()
    return gate_features(frame).join(rev[~rev.index.duplicated(keep="last")]), frame[LABELS]


def order_books(x, y, dates, start):
    """Fit on released archive labels through D−2, then price all candidate and benchmark orders."""
    cutoff = min(pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=1), pd.Timestamp("2024-12-31", tz="UTC"))
    eligible = (x.index < cutoff) & y[LABELS[:3]].notna().all(axis=1)
    train_x, train_y = x.loc[eligible], y.loc[eligible]
    pred = x.loc[dates]
    books = {}
    bases = {"flat": (0, 0, 0, 0), "buy": (1200, 1, 0, 0), "sell": (0, 0, -500, 1)}
    fair = train_y[LABELS[1]].groupby(train_y.index.hour).mean().reindex(pred.index.hour).to_numpy()
    bases["hourly"] = (fair - 1, 1, fair + 1, 1)
    for name, values in bases.items():
        books[name] = pd.DataFrame(dict(zip(COLS, values)), index=dates)
    for name in MODELS:
        fn = importlib.import_module(f"sfhackathon.fresh_market_{name}").orders
        with threadpool_limits(limits=1):
            book = fn(train_x.copy(), train_y.copy(), pred.copy()).loc[:, COLS]
        if not book.index.equals(pred.index):
            raise ValueError(f"{name}: index mismatch")
        for side in ("buy", "sell"):
            f, p = book[f"{side}_fraction"], book[f"{side}_limit"]
            if not (f.between(0, 1).all() and np.isfinite(p[f > 0]).all()):
                raise ValueError(f"{name}: invalid {side}")
            book[f"{side}_limit"] = p.clip(-500, 1200)
        simultaneous = book.buy_fraction.gt(0) & book.sell_fraction.gt(0)
        if (book.buy_limit[simultaneous] > book.sell_limit[simultaneous]).any():
            raise ValueError(f"{name}: crossed book")
        books[name] = book
    return books


def curves_for(dates, live, files=None):
    """Yield each evaluation hour's released curve, solely to the fill simulator."""
    if files is None:
        if live:
            archive = SNAPS / "curves.parquet"
            files = [archive] if archive.exists() else sorted(SNAPS.glob("curves-*.parquet"))
        else:
            months = dates.strftime("%Y-%m").unique()
            files = [HISTORY / "day_ahead_curves" / f"{month}.parquet" for month in months]
    for p in files:
        df = pd.read_parquet(p)
        for ts, group in df[df.delivery_utc.isin(dates)].groupby("delivery_utc"):
            yield ts, group[["price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]].to_numpy().T


def actual_orders():
    """Read the incumbent's finalized orders for matched-round attribution and curve subtraction."""
    rows = []
    with sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True) as db:
        for (data,) in db.execute("SELECT data FROM results WHERE complete=1"):
            obj = json.loads(data)
            rows.extend(obj.get("orders", []))
    frame = pd.DataFrame(rows)
    frame["delivery_utc"] = pd.to_datetime(frame.delivery_utc, utc=True)
    return frame


def replay(books, labels, stage, curve_files=None, own=None):
    """Score marks and curve-inserted books at a common cap. Settlement stays fixed."""
    dates = next(iter(books.values())).index
    rows = []
    live = stage == "live"
    if live:
        # Use strict price improvement for mark-only fills. Equality has unknown queue priority.
        da, settle = labels.loc[dates, LABELS[0]], labels.loc[dates, LABELS[1]]
        for name, book in books.items():
            q = 20 * (book.buy_fraction * (da < book.buy_limit) - book.sell_fraction * (da > book.sell_limit))
            rows.append(pd.DataFrame({"time": dates, "model": name, "cap": 20, "method": "marks",
                                      "net_mwh": q.values, "pnl": (q * (settle - da)).values}))
    curve_rows = []
    matched = 0
    inc = {}
    if live:
        path = SNAPS / "incumbent.parquet"
        if own is None:
            own = pd.read_parquet(path) if path.exists() else actual_orders()
        inc = dict(tuple(own.groupby("delivery_utc")))
    check = []
    index = {t: i for i,t in enumerate(dates)}
    marks = labels.loc[dates, LABELS[:2]].to_numpy()
    arrays = {name: book[COLS].to_numpy() for name, book in books.items()}
    for ts, (prices,supply,demand) in curves_for(dates, live, curve_files):
        if live and np.any(np.diff(prices) == 0):
            # The API rounds prices to four decimals after sorting the precise levels.
            # At a rounded tie include all offers at that price and all bids still eligible.
            unique, first, count = np.unique(prices, return_index=True, return_counts=True)
            prices, supply, demand = unique, supply[first + count - 1], demand[first]
        i = index[ts]
        da, settled = marks[i]
        base = clear_book(prices, supply, demand, 0, 0, 0, 0)[0]
        check.append(abs(base-da))
        if abs(base-da) > (0.001 if live else 1e-7):
            continue
        if live:
            # Undo accepted incumbent orders on rounded live curves before inserting each candidate.
            if ts not in inc:
                continue
            for order in inc[ts].itertuples():
                price = np.round(order.price_eur_mwh, 4)
                if order.side == "buy":
                    demand = demand - order.volume_mw * (prices <= price)
                else:
                    supply = supply - order.volume_mw * (prices >= price)
            if min(supply.min(), demand.min()) < -0.002 or min(np.diff(supply).min(), -np.diff(demand).max()) < -0.002:
                raise ValueError(f"Incumbent subtraction violates monotonicity {ts}")
            # Remove price rows that existed solely because of incumbent orders.
            changed = (np.diff(supply, prepend=0) > 0.0005) | (-np.diff(demand, append=0) > 0.0005)
            prices, supply, demand = prices[changed], supply[changed], demand[changed]
            book = inc[ts].set_index("side")
            bl = book.at["buy","price_eur_mwh"] if "buy" in book.index else np.nan
            sl = book.at["sell","price_eur_mwh"] if "sell" in book.index else np.nan
            bv = book.at["buy","volume_mw"] if "buy" in book.index else 0.
            sv = book.at["sell","volume_mw"] if "sell" in book.index else 0.
            recovered, buy, sell = clear_book(prices,supply,demand,np.round(bl,4),bv,np.round(sl,4),sv)
            curve_rows.append((ts,"incumbent_replay",20,"curves",buy-sell,(buy-sell)*(settled-recovered)))
            filled = book.filled_mw
            net = filled.get("buy",0.) - filled.get("sell",0.)
            curve_rows.append((ts,"incumbent_actual",20,"curves",net,book.pnl_eur.sum()))
        matched += 1
        for name, orders in arrays.items():
            bl,bf,sl,sf = orders[i]
            for cap in ([20,60,180] if name in MODELS else [20]):
                price,buy,sell = clear_book(prices,supply,demand,bl,bf*cap,sl,sf*cap)
                q = buy-sell
                curve_rows.append((ts,name,cap,"curves",q,q*(settled-price)))
    print("Zero-book matches / published curves", matched, len(check), "largest price difference", max(check,default=0))
    if not live and matched != len(dates):
        raise ValueError(f"Historical price grid mismatch: {len(dates)-matched} hours")
    rows.append(pd.DataFrame(curve_rows, columns=["time","model","cap","method","net_mwh","pnl"]))
    return pd.concat(rows,ignore_index=True)


def main(stage):
    """Write daily evidence and per-hour order books for the prespecified comparison period."""
    RESULTS.mkdir(exist_ok=True)
    if stage == "live" and not (SNAPS / "live_market.parquet").exists():
        live_panel().to_parquet(SNAPS / "live_market.parquet")
        actual_orders().loc[:, ["delivery_utc","side","price_eur_mwh","volume_mw","filled_mw","pnl_eur"]].to_parquet(SNAPS/"incumbent.parquet", index=False)
    x,y = panels(stage)
    start,end = PERIODS[stage]
    dates = x.index[x.index >= pd.Timestamp(start,tz="UTC")]
    if end:
        dates = dates[dates < pd.Timestamp(end,tz="UTC")]
    known = y.loc[dates,LABELS[:2]].notna().all(axis=1)
    dates = dates[known.groupby(dates.normalize()).transform("sum").eq(24)]
    books = order_books(x,y,dates,start)
    pd.concat(books,names=["model","delivery_utc"]).to_parquet(RESULTS/f"{stage}_books.parquet")
    hours = replay(books,y,stage)
    days = hours.assign(day=hours.time.dt.date,mwh=hours.net_mwh.abs()).groupby(["model","cap","method","day"]).agg(
        pnl=("pnl","sum"),mwh=("mwh","sum"), hours=("pnl","count"),active=("mwh",lambda v:(v>0).sum())).reset_index()
    days.to_csv(RESULTS/f"{stage}_daily.csv",index=False)
    print(days[days.cap==20].groupby(["method","model"])[["pnl","mwh"]].sum().round(1))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=PERIODS)
    main(parser.parse_args().stage)
