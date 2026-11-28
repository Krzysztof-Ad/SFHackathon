"""Select a native-tape Czech trading rule in development or score a frozen rule."""

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from replay_adaptive_strategies import neutral_pairs
from replay_spread_attribution import within_hour
from replay_spread_models import price_panels
from replay_trade_windows import read_tape, tape_path


DEVELOPMENT = [date(2026, m, d) for m in range(1, 8) for d in (7, 14, 21)]
RESERVED = [date(2026, m, 27 if (m, d) == (10, 25) else d)
            for m in range(8, 12) for d in (4, 11, 18, 25)]
REPLICATION = [date(2026, m, 3 if (m, d) == (11, 1) else d)
               for m in range(8, 12) for d in (1, 8, 15, 22)]
LIMITS = (0, 8, 20, -5, -15)
# Assigned from April–July validation before opening the reserved workbooks.
WINNER = ("native adjustment hourly", 0)


def window_cash(prints, da, side, premium):
    """Return MWh allocated and euros at the early limit and later mandatory exit."""
    limit = da + side * premium
    recent = {}
    if premium < 0:
        for lead, energy, price in prints:
            bucket = int(np.ceil(lead / 900))
            if 7 <= bucket <= 17:
                totals = recent.setdefault(bucket, [0., 0.])
                totals[0] += energy
                totals[1] += energy * price
    seconds = {}
    for lead, energy, price in prints:
        early = 90 * 60 < lead <= 240 * 60
        if early and premium < 0:
            previous = recent.get(int(np.ceil(lead / 900)) + 1)
            if previous is None or previous[0] < 1:
                continue
            # Limit known at start of bucket and at least €2 favorable to the DA price.
            limit = side * max(side * da + 2, side * previous[1] / previous[0] - premium)
        if early and premium and side * (price - limit) > 0:
            trade_price = limit
        elif 5 * 60 < lead <= 90 * 60:
            trade_price = price
        else:
            continue
        bucket = seconds.setdefault(lead, [0., 0.])
        bucket[0] += energy
        bucket[1] += trade_price * energy
    filled = cash = 0.
    for lead in sorted(seconds, reverse=True):
        energy, value = seconds[lead]
        take = min(1 - filled, .1 * energy)
        filled += take
        cash += take * value / energy
        if filled >= 1:
            break
    return filled, cash


def outcomes(dates, auction, index, folder, download, limits=LIMITS):
    """Read just the requested tape dates and return side-specific cash and native training targets."""
    targets, scores = {}, {}
    for d in dates:
        day = pd.Timestamp(d)
        path = tape_path(folder, d, download)
        native, combined = read_tape(path, d)
        if (combined[:, 0] <= 0).any() or auction.loc[day].isna().any() or index.loc[day].isna().any():
            raise ValueError(f"Incomplete official/tape date {day}")
        da, official = auction.loc[day].to_numpy(), index.loc[day].to_numpy()
        raw = np.empty(96)
        for premium in limits:
            for side in (-1, 1):
                cash = np.zeros((96, 3))
                for q in range(96):
                    filled, proceeds = window_cash(native[q], da[q], side, premium)
                    residual = 1 - filled
                    spread = proceeds + residual * official[q] - da[q]
                    cash[q] = side * spread - 2 - 10 * residual, side * spread - 10 - 50 * residual, residual
                    if not premium:
                        raw[q] = spread
                scores[day, premium, side] = cash
        targets[day] = raw
    return pd.DataFrame(targets).T.sort_index(), scores


def features(auction, index):
    """Build gate-available cross-quarter features from Czech market history, in EUR/MWh."""
    spread = index - auction
    slot = spread.shift(2).rolling(28, min_periods=20).mean()
    mean_da = auction.shift(2).rolling(28, min_periods=20).mean()
    prior_da = auction.shift(1).fillna(mean_da)
    slot_median = spread.shift(2).rolling(28, min_periods=20).median()
    prior_smooth = prior_da.T.rolling(9, center=True, min_periods=1).mean().T
    mean_smooth = mean_da.T.rolling(9, center=True, min_periods=1).mean().T
    panels = [slot, slot_median, -within_hour(mean_da), -within_hour(prior_da),
              mean_smooth - mean_da, prior_smooth - prior_da, prior_da - mean_da]
    return [p.sub(p.mean(axis=1), axis=0) for p in panels]


def ranks(signal):
    """Return twelve buys and twelve sells, using earlier delivery slots to resolve ties."""
    high = np.argsort(-signal, kind="stable")[:12]
    low = np.argsort(signal, kind="stable")
    orders = np.zeros(96, dtype=int)
    orders[high] = 1
    orders[low[~np.isin(low, high)][:12]] = -1
    return orders


def hourly_ranks(signal):
    """Choose the twelve hours with largest forecast within-hour buy/sell spread."""
    curves = signal.reshape(24, 4)
    highs = curves.argmax(axis=1)
    lows = curves.argmin(axis=1)
    # A flat four-quarter forecast still has distinct legs under the fixed-volume contract.
    lows = np.where(lows == highs, (highs + 1) % 4, lows)
    hours = np.argsort(-np.ptp(curves, axis=1), kind="stable")[:12]
    orders = np.zeros(96, dtype=int)
    orders[hours * 4 + highs[hours]] = 1
    orders[hours * 4 + lows[hours]] = -1
    return orders


def entry(day, targets, auction, index, panels, hurdle_orders):
    """Fit on eligible development tapes and return the competing pre-auction order vectors."""
    history = targets.loc[:day - pd.Timedelta(days=2)]
    history = history[history.index.isin(pd.to_datetime(DEVELOPMENT))]
    history = history.loc[[d for d in history.index if all(p.loc[d].notna().all() for p in panels)]]
    train = np.stack([p.loc[history.index].to_numpy() for p in panels], axis=-1)
    x = np.stack([p.loc[day].to_numpy() for p in panels], axis=-1)
    if not np.isfinite(x).all():
        raise ValueError(f"Missing gate features for {day}")
    y = history.sub(history.mean(axis=1), axis=0).to_numpy()
    model = make_pipeline(StandardScaler(), Ridge(alpha=200))
    model.fit(train.reshape(-1, train.shape[-1]), y.ravel())
    residual = (y - model.predict(train.reshape(-1, train.shape[-1])).reshape(y.shape)).mean(axis=0)
    shrink = len(history) / (len(history) + 15)
    ridge = model.predict(x) + shrink * residual
    correction = history.to_numpy() - (index - auction).loc[history.index].to_numpy()
    last_week = (index.loc[day - pd.Timedelta(days=7)] - auction.loc[day - pd.Timedelta(days=7)])
    signals = {"native ridge": ridge, "native adjustment": x[:, 0] + shrink * correction.mean(axis=0),
               "published ranks": x[:, 0], "published median": x[:, 1], "DA shape": x[:, 2],
               "week lag": last_week.to_numpy() if last_week.notna().all() else x[:, 0]}
    orders = {name: ranks(value) for name, value in signals.items()}
    orders.update({name + " hourly": hourly_ranks(value) for name, value in signals.items()})
    orders.update({"published hurdle": hurdle_orders.loc[day].to_numpy(), "no trade": np.zeros(96, dtype=int)})
    return orders



def report(cash, winner):
    """Show cash, risk and paired differences by date at primary and stress costs."""
    totals = cash.groupby(["entry", "premium"])[["net", "stress", "buys", "sells", "residual"]].sum()
    print("Totals by policy and limit (0 means mandatory only):\n", totals.round(2).to_string())
    name, premium = winner
    chosen = cash[(cash.entry == name) & (cash.premium == premium)].set_index("day")
    print("Chosen daily:\n", chosen[["net", "stress", "residual"]].round(2).to_string())
    for (policy, limit), group in cash.groupby(["entry", "premium"]):
        if policy.startswith("native") and (policy, limit) != winner:
            continue
        if limit not in {0, premium}:
            continue
        r = group.set_index("day")
        delta = chosen.net - r.net
        curve = np.r_[0, r.net.cumsum()]
        print(policy, limit, "net/MWh, worst, DD, positive days, largest-day share; paired delta, wins, stress delta",
              round(r.net.sum() / max(1, r.buys.sum()+r.sells.sum()), 3), round(r.net.min(), 2),
              round(np.max(np.maximum.accumulate(curve) - curve), 2), int((r.net>0).sum()),
              round(r.net.max()/r.net.sum(), 3) if r.net.sum()>0 else None,
              round(delta.sum(),2), int((delta>1e-8).sum()), round((chosen.stress-r.stress).sum(),2))

    controls = cash[(cash.premium == premium) & ~cash.entry.str.startswith("native") &
                    ~cash.entry.isin(["no trade", "published hurdle"])]
    daily = controls.pivot(index="day", columns="entry", values="net")
    strongest = daily.sum().idxmax()
    paired = chosen.net - daily[strongest]
    stress = controls[controls.entry == strongest].set_index("day").stress
    rng = np.random.default_rng(17)
    draws = np.zeros(10000)
    for _, group in paired.groupby(paired.index.month):
        draws += rng.choice(group, (10000, len(group)), replace=True).sum(axis=1)
    mwh = chosen.buys.sum() + chosen.sells.sum()
    print("Matched controls beaten", int((chosen.net.sum() > daily.sum()).sum()), "/", len(daily.columns),
          "strongest", strongest, "paired EUR, EUR/MWh, stratified 95% EUR/MWh interval",
          round(paired.sum(), 2), round(paired.sum()/mwh, 3), np.quantile(draws/mwh, [.025,.975]).round(3),
          "stress delta", round((chosen.stress-stress).sum(), 2))
    comparison = pd.DataFrame({"challenger": chosen.net, "best control": daily[strongest],
                               "paired delta": paired})
    print("By month (matched control):\n", comparison.groupby(comparison.index.month).sum().round(2).to_string())


def run(args):
    """Replay the chronological development stage or the locked reserved-date comparison."""
    auction, index = price_panels(args.workbooks)
    panels = features(auction, index)
    hurdle = neutral_pairs((index-auction).shift(2).rolling(28, min_periods=20).mean(), 2)
    development_limits = LIMITS if args.stage == "development" else (0,)
    targets, scores = outcomes(DEVELOPMENT, auction, index, args.tape_folder, False, development_limits)
    dates = DEVELOPMENT[9:]
    if args.stage != "development":
        if WINNER is None:
            raise ValueError("Freeze a development winner before scoring reserved dates.")
        dates = RESERVED if args.stage == "reserved" else REPLICATION
        _, scores = outcomes(dates, auction, index, args.tape_folder, args.download, sorted({0, WINNER[1]}))
    records = []
    for d in dates:
        day = pd.Timestamp(d)
        for name, orders in entry(day, targets, auction, index, panels, hurdle).items():
            if args.stage != "development" and name.startswith("native") and name != WINNER[0]:
                continue
            for limit in LIMITS:
                if args.stage != "development" and limit not in {0, WINNER[1]}:
                    continue
                if args.stage == "development" and name.endswith(" hourly") and limit:
                    continue
                if name == "no trade" and limit:
                    continue
                total = sum(scores[day, limit, side][orders==side].sum(axis=0) for side in (-1, 1))
                records.append((day, name, limit, *total, (orders==1).sum(), (orders==-1).sum()))
    cash = pd.DataFrame(records, columns=["day","entry","premium","net","stress","residual","buys","sells"])
    chosen = WINNER
    if args.stage == "development":
        candidates = cash[cash.entry.str.startswith("native")]
        chosen = candidates.groupby(["entry","premium"]).net.sum().idxmax()
    print("Chosen:", chosen)
    report(cash, chosen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["development", "reserved", "replication"])
    parser.add_argument("workbooks", nargs=2)
    parser.add_argument("tape_folder", type=Path)
    parser.add_argument("--download", action="store_true", help="Fetch missing reserved tapes when scoring.")
    run(parser.parse_args())
