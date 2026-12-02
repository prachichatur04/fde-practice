from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models import PurchaseOrder, format_errors
from app.service import transform_to_erp

VALID = {
    "order_id": "PO-1",
    "supplier": "Acme Corp",
    "product": "Widget",
    "quantity": 3,
    "unit_price": "12.50",
}


def errors_for(data: dict) -> list[str]:
    with pytest.raises(ValidationError) as exc:
        PurchaseOrder.model_validate(data)
    return format_errors(exc.value)


def test_valid_order_passes_and_trims_whitespace():
    order = PurchaseOrder.model_validate({**VALID, "supplier": "  Acme Corp  "})
    assert order.supplier == "Acme Corp"
    assert order.unit_price == Decimal("12.50")


def test_xml_style_string_numbers_are_accepted():
    order = PurchaseOrder.model_validate({**VALID, "quantity": "7", "unit_price": "1.5"})
    assert order.quantity == 7


@pytest.mark.parametrize("field", ["order_id", "supplier", "product", "quantity", "unit_price"])
def test_missing_mandatory_field(field):
    data = {k: v for k, v in VALID.items() if k != field}
    assert f"{field}: is required" in errors_for(data)


def test_null_counts_as_missing():
    assert "supplier: is required" in errors_for({**VALID, "supplier": None})


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("quantity", 0, "quantity: must be greater than 0"),
        ("quantity", -5, "quantity: must be greater than 0"),
        ("quantity", Decimal("2.5"), "quantity: must be a whole number"),
        ("quantity", True, "quantity: must be a number, not a boolean"),
        ("unit_price", 0, "unit_price: must be greater than 0"),
        ("unit_price", "1.999", "unit_price: must have at most 2 decimal places"),
        ("unit_price", "abc", "unit_price: must be a valid number"),
        ("supplier", "   ", "supplier: must not be empty"),
        ("order_id", "PO 1!", "order_id: may only contain letters, digits, '-' and '_'"),
    ],
)
def test_invalid_values(field, value, expected):
    assert expected in errors_for({**VALID, field: value})


def test_all_errors_are_collected():
    errors = errors_for({"order_id": "PO-1", "quantity": 0})
    assert len(errors) == 4  # supplier, product, unit_price missing + quantity


def test_transform_to_erp_format():
    order = PurchaseOrder.model_validate({**VALID, "supplier": "Acme Corp, Inc."})
    erp = transform_to_erp(order, "json", "2026-12-02T12:00:00Z").model_dump(mode="json")
    assert erp == {
        "erp_order_id": "PO-1",
        "vendor": {"name": "Acme Corp, Inc.", "code": "ACME-CORP-INC"},
        "line_items": [
            {"line_no": 1, "sku": "Widget", "quantity": 3, "unit_price": "12.50", "line_total": "37.50"}
        ],
        "total_amount": "37.50",
        "currency": "USD",
        "source_format": "json",
        "received_at": "2026-12-02T12:00:00Z",
    }
