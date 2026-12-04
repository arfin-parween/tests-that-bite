"""A tiny checkout module used to demo tests-that-bite."""

COUPONS = {"SAVE10": 0.10, "SAVE25": 0.25}


def shipping_cost(subtotal, country):
    """US orders of 50.00 or more ship free; other US orders cost 5.99; international is a flat 15.00."""
    if country != "US":
        return 15.00
    if subtotal >= 50:
        return 0.0
    return 5.99


def apply_coupon(subtotal, code):
    """Apply a coupon code (case-insensitive). Unknown codes raise ValueError."""
    if code is None:
        return subtotal
    rate = COUPONS.get(code.upper())
    if rate is None:
        raise ValueError(f"unknown coupon: {code}")
    discounted = subtotal * (1 - rate)
    return round(max(discounted, 0), 2)


def order_total(items, country="US", coupon=None):
    """items is a list of (unit_price, quantity). Free shipping is judged on the discounted subtotal."""
    subtotal = sum(price * qty for price, qty in items)
    subtotal = apply_coupon(subtotal, coupon)
    return round(subtotal + shipping_cost(subtotal, country), 2)
