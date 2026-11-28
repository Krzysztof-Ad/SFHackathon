"""Replay daily battery dispatch using the two OTE annual market workbooks."""

import sys

import numpy as np
import pandas as pd

from replay_spread_models import observations, price_panels


# Each adjacent transition fits the grid-side quarter-hour power bound in both directions.
SOC = np.r_[np.arange(9) * .225, 2.]
DEST = np.clip(np.arange(len(SOC))[:, None] + [0, 1, -1], 0, len(SOC) - 1)
DELTA = SOC[DEST] - SOC[:, None]
BUY = DELTA.clip(min=0) / .9
SELL = (-DELTA).clip(min=0)
WEAR = 4.


def optimize(prices):
    """Return grid-side MWh bought and sold per quarter for an empty-to-empty day."""
    value = np.full(len(SOC), -np.inf)
    value[0] = 0.
    decisions = np.empty((len(prices), len(SOC)), dtype=int)
    for quarter in reversed(range(len(prices))):
        cash = prices[quarter] * (SELL - BUY) - WEAR * SELL
        feasible = cash + value[DEST]
        decisions[quarter] = feasible.argmax(axis=1)
        value = feasible.max(axis=1)
    state = 0
    buy, sell = np.zeros(len(prices)), np.zeros(len(prices))
    for quarter, actions in enumerate(decisions):
        action = actions[state]
        buy[quarter], sell[quarter] = BUY[state, action], SELL[state, action]
        state = DEST[state, action]
    return buy, sell


def replay(auction, intraday):
    """Evaluate pre-gate daily schedules and an oracle on matched complete delivery days."""
    eligible = observations(auction, intraday).groupby("day").size()
    profile = auction.shift(2).rolling(28, min_periods=20).mean()
    fixed_buy, fixed_sell = np.zeros(96), np.zeros(96)
    fixed_buy[:8], fixed_sell[72:80] = .25, .225
    daily = []
    for day in eligible.index[(eligible == 96) & (eligible.index >= "2026-01-01")]:
        actual = auction.loc[day].to_numpy()
        forecasts = {"yesterday": auction.loc[day - pd.Timedelta(days=1)].to_numpy(),
                     "week": auction.loc[day - pd.Timedelta(days=7)].to_numpy(),
                     "profile": profile.loc[day].to_numpy(), "oracle": actual}
        if any(not np.isfinite(f).all() for f in forecasts.values()):
            continue
        schedules = {"idle": (np.zeros(96), np.zeros(96)), "fixed": (fixed_buy, fixed_sell)}
        schedules.update({name: optimize(prices) for name, prices in forecasts.items()})
        for name, (buy, sell) in schedules.items():
            daily.append((day, name, actual @ (sell - buy), buy.sum(), sell.sum()))
    return pd.DataFrame(daily, columns=["day", "policy", "gross", "in", "out"])


if __name__ == "__main__":
    days = replay(*price_panels(sys.argv[1:]))
    for start, end in [("2026-01-01", "2026-07-31"), ("2026-08-01", "2026-10-31"),
                       ("2026-11-02", "2026-11-25")]:
        print(start, end)
        for name, rows in days[days.day.between(start, end)].groupby("policy"):
            net = rows.gross - WEAR * rows.out
            print(name, "days", len(net), "gross/net4/net12 EUR",
                  *(round((rows.gross - w * rows.out).sum()) for w in (0, WEAR, 12)),
                  "net4/day", round(net.mean(), 2), "grid input/output MWh",
                  round(rows["in"].sum(), 1), round(rows.out.sum(), 1),
                  "loss/idle days", (net < -1e-8).sum(), (rows.out == 0).sum())
