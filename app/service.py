"""Order processing pipeline: validate -> dedupe -> transform -> ERP submit -> persist."""

import re
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import ValidationError

from app import db, erp
from app.models import ErpOrder, LineItem, PurchaseOrder, Vendor, format_errors

CENT = Decimal("0.01")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def vendor_code(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")


def transform_to_erp(order: PurchaseOrder, source_format: str, received_at: str) -> ErpOrder:
    unit_price = order.unit_price.quantize(CENT)
    line_total = (unit_price * order.quantity).quantize(CENT)
    return ErpOrder(
        erp_order_id=order.order_id,
        vendor=Vendor(name=order.supplier, code=vendor_code(order.supplier)),
        line_items=[
            LineItem(
                line_no=1,
                sku=order.product,
                quantity=order.quantity,
                unit_price=unit_price,
                line_total=line_total,
            )
        ],
        total_amount=line_total,
        source_format=source_format,
        received_at=received_at,
    )


def _raw_order_id(raw) -> str | None:
    if isinstance(raw, dict) and raw.get("order_id") is not None:
        return str(raw["order_id"]).strip()[:50] or None
    return None


def _process_one(conn, raw, file_type: str, received_at: str, seen: set[str]) -> dict:
    order_id = _raw_order_id(raw)

    if not isinstance(raw, dict):
        return {"order_id": None, "status": "INVALID", "errors": ["order: must be an object"]}

    try:
        order = PurchaseOrder.model_validate(raw)
    except ValidationError as exc:
        return {"order_id": order_id, "status": "INVALID", "errors": format_errors(exc)}

    if order.order_id in seen:
        return {
            "order_id": order.order_id,
            "status": "DUPLICATE",
            "errors": [f"order_id '{order.order_id}' appears more than once in this file"],
        }
    seen.add(order.order_id)

    if db.order_already_succeeded(conn, order.order_id):
        return {
            "order_id": order.order_id,
            "status": "DUPLICATE",
            "errors": [f"order_id '{order.order_id}' has already been processed"],
        }

    erp_order = transform_to_erp(order, file_type, received_at)
    payload = erp_order.model_dump(mode="json")
    try:
        reference = erp.submit(erp_order)
    except erp.ErpError as exc:
        return {"order_id": order.order_id, "status": "ERP_ERROR", "errors": [str(exc)], "erp_payload": payload}

    return {
        "order_id": order.order_id,
        "status": "SUCCESS",
        "errors": [],
        "erp_payload": payload,
        "erp_reference": reference,
    }


def process_upload(filename: str, file_type: str, raw_orders: list) -> dict:
    received_at = _now()
    results = []
    seen: set[str] = set()

    with db.connect() as conn:
        upload_id = db.create_upload(conn, filename, file_type, received_at)
        for raw in raw_orders:
            result = _process_one(conn, raw, file_type, received_at, seen)
            try:
                db.insert_result(conn, upload_id, result, received_at)
            except sqlite3.IntegrityError:
                # Unique index caught a concurrent duplicate success.
                result = {
                    "order_id": result["order_id"],
                    "status": "DUPLICATE",
                    "errors": [f"order_id '{result['order_id']}' has already been processed"],
                }
                db.insert_result(conn, upload_id, result, received_at)
            results.append(result)

        success = sum(1 for r in results if r["status"] == "SUCCESS")
        failed = len(results) - success
        db.finalize_upload(conn, upload_id, len(results), success, failed)

    return {
        "upload_id": upload_id,
        "filename": filename,
        "file_type": file_type,
        "created_at": received_at,
        "total": len(results),
        "success": success,
        "failed": failed,
        "results": results,
    }
