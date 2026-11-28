"""Build the guarded 60 MW daylight tight-span trial from the complete native V3 book."""

from collections import defaultdict
from dataclasses import replace

import numpy as np

from sfhackathon.strategy import BUFFER, _ladder_offsets

POLICY = "60mw_daylight_tight14"


def tightened_daylight_book(brief, original):
    """Return the full 480-row book with a €14/MWh passive span only at hours 06–17 UTC."""
    caps = brief["order_constraints"]
    products = tuple(brief["products"])
    if (
        caps["max_buy_mw_per_product"] != 60
        or caps["max_sell_mw_per_product"] != 60
        or caps["max_orders_per_side_per_product"] != 10
        or len(products) != 24
        or len(set(products)) != 24
        or len(original) != 480
    ):
        raise ValueError("Trial requires all 24 hourly products and ten 6 MW rungs per side")
    groups = defaultdict(list)
    for order in original:
        groups[order.delivery_utc, order.side].append(order)
    margins = _ladder_offsets(10, span=14)
    replacement = []
    for product in products:
        bids = sorted(groups[product, "buy"], key=lambda order: -order.price_eur_mwh)
        asks = sorted(groups[product, "sell"], key=lambda order: order.price_eur_mwh)
        if len(bids) != 10 or len(asks) != 10 or any(order.volume_mw != 6 for order in bids + asks):
            raise ValueError("Trial requires exactly ten 6 MW rungs per side on every product")
        if not 6 <= product.hour <= 17:
            replacement.extend(bids + asks)
            continue
        best_bid, best_ask = bids[0].price_eur_mwh, asks[0].price_eur_mwh
        if abs(best_ask - best_bid - 2 * BUFFER) > 0.00011:
            raise ValueError("Cannot recover the native center from the inner limits")
        center = (best_bid + best_ask) / 2
        buy_prices = np.round(center - margins, 4)
        sell_prices = np.round(center + margins, 4)
        for orders, prices in ((bids, buy_prices), (asks, sell_prices)):
            replacement.extend(
                replace(order, price_eur_mwh=float(price))
                for order, price in zip(orders, prices, strict=True)
            )
    return replacement
