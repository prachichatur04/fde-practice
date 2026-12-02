"""Simulated ERP service.

Deterministic so demos and tests are repeatable: any order whose total exceeds
the supplier credit limit is rejected; everything else is accepted and given
an ERP reference number.
"""

import uuid
from decimal import Decimal

from app.models import ErpOrder

CREDIT_LIMIT = Decimal("1000000.00")


class ErpError(Exception):
    pass


def submit(order: ErpOrder) -> str:
    if order.total_amount > CREDIT_LIMIT:
        raise ErpError(
            f"ERP rejected: order total {order.total_amount} exceeds credit limit {CREDIT_LIMIT}"
        )
    return f"ERP-{uuid.uuid4().hex[:8].upper()}"
