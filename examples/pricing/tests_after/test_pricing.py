# The same module after tests-that-bite: every test pins a concrete, independently computed value.
import pytest

from pricing import apply_coupon, order_total, shipping_cost


@pytest.mark.parametrize(
    "subtotal, country, expected",
    [
        (49.99, "US", 5.99),   # just under the threshold pays shipping
        (50.00, "US", 0.0),    # exactly 50 ships free (boundary)
        (120.00, "DE", 15.00), # international never ships free
    ],
)
def test_shipping_cost(subtotal, country, expected):
    assert shipping_cost(subtotal, country) == expected


@pytest.mark.parametrize(
    "code, expected",
    [("SAVE10", 90.0), ("SAVE25", 75.0), ("save10", 90.0)],  # lowercase must work too
)
def test_apply_coupon_rates(code, expected):
    assert apply_coupon(100, code) == expected


def test_no_coupon_leaves_subtotal_unchanged():
    assert apply_coupon(42.5, None) == 42.5


def test_unknown_coupon_is_rejected_not_ignored():
    with pytest.raises(ValueError, match="unknown coupon"):
        apply_coupon(10, "BOGUS")


def test_order_total_multiplies_quantity():
    # 3 x 10.00 = 30.00, under the free-shipping line, + 5.99
    assert order_total([(10, 3)]) == 35.99


def test_free_shipping_uses_discounted_subtotal():
    # 2 x 25.00 = 50.00, SAVE10 -> 45.00, which is under 50, so shipping applies
    assert order_total([(25, 2)], coupon="SAVE10") == 50.99
