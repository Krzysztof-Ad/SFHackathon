"""Compare Czech uniform-price limit policies using two OTE annual workbooks."""

import sys

import numpy as np
import pandas as pd

from replay_spread_models import observations, price_panels


def orders(auction, intraday):
    """Select (direction, DA limit) by expected EUR per 1 MWh opportunity, allowing no bid."""
    observed = np.isfinite(auction) & np.isfinite(intraday)
    auction, intraday = auction[observed], intraday[observed]
    best = dict.fromkeys(("market", "joint", "independent"), (0., 0, 0.))
    if not len(auction):
        return best
    thresholds = np.quantile(auction, [.25, .5, .75]).round(2)
    for side in (1, -1):
        for limit in (side * np.inf, *thresholds):
            fill = side * (auction - limit) <= 0
            if not fill.any():
                continue
            joint = (side * (intraday[fill] - auction[fill]) - 2).sum() / len(auction)
            independent = (side * (intraday.mean() - auction[fill]) - 2).sum() / len(auction)
            scores = {"joint": joint, "independent": independent}
            if np.isinf(limit):
                scores["market"] = joint
            for policy, score in scores.items():
                if score > best[policy][0]:
                    best[policy] = (score, side, limit)
    return best


def replay(auction, intraday, eligible):
    """Replay daily bids from 84 calendar days of completed price pairs through D−2."""
    records = []
    for day, group in eligible.groupby("day"):
        window = slice(day - pd.Timedelta(days=85), day - pd.Timedelta(days=2))
        a, i = auction.loc[window].to_numpy(), intraday.loc[window].to_numpy()
        for hour, quarters in group.groupby((group.period.astype(int) - 1) // 4):
            slots = slice(hour * 4, hour * 4 + 4)
            choices = orders(a[:, slots].ravel(), i[:, slots].ravel())
            for name, (_, side, limit) in choices.items():
                for row in quarters.itertuples():
                    fill = bool(side and side * (row.auction - limit) <= 0)
                    records.append((day, name, side, fill, fill and row.auction == limit,
                                    side * row.spread))
    return pd.DataFrame(records, columns=["day", "policy", "side", "fill", "tie", "spread"])


def report(results):
    """Print order counts, accepted/rejected signed spreads and cash under both fees."""
    for name, rows in results.groupby("policy"):
        bid = rows.side.ne(0)
        fill = rows.fill
        net = (rows.spread - 2) * fill
        print(name, "quarters/days/no bid/bids/fills/ties", len(rows), rows.day.nunique(),
              (~bid).sum(), bid.sum(), fill.sum(), rows.tie.sum(),
              "filled/rejected gross spread", round(rows.spread[fill].mean(), 2),
              round(rows.spread[bid & ~fill].mean(), 2),
              "net2/net10", round(net.sum()), round(net.sum() - 8 * fill.sum()),
              "worst day net2", round(net.groupby(rows.day).sum().min()),
              "monthly net2", net.groupby(rows.day.dt.month).sum().round().tolist())


if __name__ == "__main__":
    auction, intraday = price_panels(sys.argv[1:])
    rows = observations(auction, intraday)
    results = replay(auction, intraday, rows[rows.day >= "2026-01-01"])
    for start, end in [("2026-01-01", "2026-07-31"), ("2026-08-01", "2026-10-31"),
                       ("2026-11-02", "2026-11-25")]:
        print(start, end)
        report(results[results.day.between(start, end)])
