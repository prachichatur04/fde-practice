from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

REQUIRED_FIELDS = ("order_id", "supplier", "product", "quantity", "unit_price")


class PurchaseOrder(BaseModel):
    """Inbound purchase order as submitted by a supplier (JSON or XML)."""

    model_config = ConfigDict(str_strip_whitespace=True, coerce_numbers_to_str=True, extra="ignore")

    order_id: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    supplier: str = Field(min_length=1, max_length=100)
    product: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0, le=1_000_000)
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)

    @model_validator(mode="before")
    @classmethod
    def drop_nulls(cls, data: Any) -> Any:
        # Treat explicit nulls as missing so the error reads "is required".
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v is not None}
        return data

    @field_validator("quantity", "unit_price", mode="before")
    @classmethod
    def reject_booleans(cls, v: Any) -> Any:
        if isinstance(v, bool):
            raise ValueError("must be a number, not a boolean")
        return v


class Vendor(BaseModel):
    name: str
    code: str


class LineItem(BaseModel):
    line_no: int
    sku: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class ErpOrder(BaseModel):
    """Standardized ERP-compatible order format."""

    erp_order_id: str
    vendor: Vendor
    line_items: list[LineItem]
    total_amount: Decimal
    currency: str = "USD"
    source_format: str
    received_at: str


_FRIENDLY = {
    "missing": lambda e: "is required",
    "string_too_short": lambda e: "must not be empty",
    "string_too_long": lambda e: f"must be at most {e['ctx']['max_length']} characters",
    "string_pattern_mismatch": lambda e: "may only contain letters, digits, '-' and '_'",
    "string_type": lambda e: "must be a string",
    "greater_than": lambda e: f"must be greater than {e['ctx']['gt']}",
    "less_than_equal": lambda e: f"must be at most {e['ctx']['le']}",
    "int_parsing": lambda e: "must be a whole number",
    "int_from_float": lambda e: "must be a whole number",
    "int_type": lambda e: "must be a whole number",
    "decimal_parsing": lambda e: "must be a valid number",
    "decimal_type": lambda e: "must be a valid number",
    "decimal_max_places": lambda e: "must have at most 2 decimal places",
    "decimal_max_digits": lambda e: "is too large",
    "finite_number": lambda e: "must be a finite number",
}


def format_errors(exc: ValidationError) -> list[str]:
    messages = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err["loc"]) or "order"
        formatter = _FRIENDLY.get(err["type"])
        if formatter:
            try:
                msg = formatter(err)
            except (KeyError, TypeError):
                msg = err["msg"]
        else:
            msg = err["msg"].removeprefix("Value error, ")
        messages.append(f"{field}: {msg}")
    return messages
