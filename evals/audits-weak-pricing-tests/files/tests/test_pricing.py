# Typical AI-written tests: green, plentiful, and almost toothless.
import pytest

import pricing
from pricing import apply_coupon, order_total, shipping_cost


def test_shipping_cost_returns_float():
    assert isinstance(shipping_cost(20, "US"), float)


def test_international_shipping():
    assert shipping_cost(20, "DE") > 0


def test_apply_coupon_works():
    assert apply_coupon(100, "SAVE10") is not None


def test_apply_coupon_reduces_price():
    assert apply_coupon(100, "SAVE25") < 100


def test_unknown_coupon_raises():
    with pytest.raises(Exception):
        apply_coupon(10, "BOGUS")


def test_order_total_is_positive():
    assert order_total([(10, 2)]) > 0


def test_order_total_calls_shipping(monkeypatch):
    calls = []
    monkeypatch.setattr(pricing, "shipping_cost", lambda s, c: calls.append((s, c)) or 0)
    pricing.order_total([(10, 1)])
    assert len(calls) == 1
