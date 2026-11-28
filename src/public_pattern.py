"""Build paper orders from publicly estimated six-hour exposures."""

from datetime import timedelta

from sf_hackathon_client import Order

# Net MW estimated only from public release intervals ending by 2025-09-30 noon.
EXPOSURES = {
    "aLLMighty aLLMonds": (6.84, 43.62, -28.01, 14.12),
    "gex": (27.57, 50.62, -3.36, 18.07),
    "Els Quantre Fantàstics": (-36.87, 41.20, -4.03, 34.32),
    "median": (6.84, 43.62, -4.03, 18.07),
}


def plan_pattern_orders(brief, style="median"):
    """Express one frozen net-MW profile on the brief's UTC products at marketable limits."""
    products = list(brief["products"])
    bounds = brief["order_constraints"]
    if not products or any(p.utcoffset() != timedelta(0) for p in products):
        raise ValueError("Expected UTC delivery products")
    expected = [products[0] + timedelta(hours=i) for i in range(24)]
    if (
        products != expected
        or products[0].hour != 0
        or bounds["max_orders_per_side_per_product"] < 1
    ):
        raise ValueError("Expected 24 consecutive hourly auction products")
    orders = []
    for product in products:
        net = EXPOSURES[style][product.hour // 6]
        side = "buy" if net > 0 else "sell"
        cap = bounds[f"max_{side}_mw_per_product"]
        if abs(net) > cap:
            raise ValueError("The active cap cannot express this research profile")
        limit = bounds["price_cap_eur_mwh" if net > 0 else "price_floor_eur_mwh"]
        orders.append(Order(product, side, limit, abs(net)))
    return orders
