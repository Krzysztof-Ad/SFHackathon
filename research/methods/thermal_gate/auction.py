"""Single-hour auction replay for the organizer's cumulative step curves."""

import numpy as np


def _clearing_index(supply: np.ndarray, demand: np.ndarray) -> int:
    # At bid price p, demand includes buyers with limit p. The next row
    # excludes them. A crossing between those demand levels clears at p.
    demand_above = np.r_[demand[1:], 0.0]
    return int(np.argmax(supply >= demand_above))


def clear_book(
    prices: np.ndarray,
    supply: np.ndarray,
    demand: np.ndarray,
    buy_limit: float,
    buy_mw: float,
    sell_limit: float,
    sell_mw: float,
) -> tuple[float, float, float]:
    """Return clearing EUR/MWh and team buy and sell fills in MW.

    The input arrays are sorted by distinct price and contain supply at or
    below each price and demand at or above it. Set a side's MW to zero to
    ignore its limit. Historical orders rank ahead of the team at equal limits.
    """
    limits = []
    if buy_mw:
        limits.append(buy_limit)
    if sell_mw:
        limits.append(sell_limit)
    if not limits:
        return float(prices[_clearing_index(supply, demand)]), 0.0, 0.0

    grid = np.union1d(prices, limits)
    historical_supply = np.r_[0.0, supply][np.searchsorted(prices, grid, side="right")]
    historical_demand = np.r_[demand, 0.0][np.searchsorted(prices, grid, side="left")]
    combined_supply = historical_supply + sell_mw * (grid >= sell_limit)
    combined_demand = historical_demand + buy_mw * (grid <= buy_limit)
    index = _clearing_index(combined_supply, combined_demand)
    price = float(grid[index])
    volume = min(combined_supply[index], combined_demand[index])

    buy_fill = 0.0
    if buy_mw and price <= buy_limit:
        ahead = historical_demand[np.searchsorted(grid, buy_limit)]
        buy_fill = float(np.clip(volume - ahead, 0.0, buy_mw))

    sell_fill = 0.0
    if sell_mw and price >= sell_limit:
        ahead = historical_supply[np.searchsorted(grid, sell_limit)]
        sell_fill = float(np.clip(volume - ahead, 0.0, sell_mw))

    return price, buy_fill, sell_fill
