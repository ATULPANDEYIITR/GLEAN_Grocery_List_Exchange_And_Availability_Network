import pytest

from glean_grocery_list_exchange_and_availability_network.errors import ValidationError
from glean_grocery_list_exchange_and_availability_network.validation import (
    require_aware_datetime, require_currency, require_items, require_money, require_quantity,
)


def test_quantity_and_money_are_normalized():
    assert require_quantity("2.500") == "2.5"
    assert require_money("12") == "12.00"


@pytest.mark.parametrize("value", [0, -1, "NaN", "Infinity", "not-a-number"])
def test_invalid_quantities_are_rejected(value):
    with pytest.raises(ValidationError):
        require_quantity(value)


@pytest.mark.parametrize("value", ["1.001", "-0.01", "NaN", "1e20"])
def test_invalid_money_is_rejected(value):
    with pytest.raises(ValidationError):
        require_money(value)


def test_currency_and_timezone_validation():
    assert require_currency("inr") == "INR"
    with pytest.raises(ValidationError):
        require_currency("RUPEES")
    with pytest.raises(ValidationError):
        require_aware_datetime("2026-12-28T10:00:00")


def test_item_input_is_copied_and_normalized():
    source = [{"product_name": "  Rice  ", "quantity": 2, "unit": " KG "}]
    normalized = require_items(source)
    assert normalized == [{"product_name": "Rice", "quantity": "2", "unit": "kg"}]
    assert source[0]["product_name"] == "  Rice  "
