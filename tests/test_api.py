import json
from collections import Counter


def statuses(body):
    return Counter(r["status"] for r in body["results"])


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_dashboard_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Supplier Order Integration Portal" in res.text


def test_valid_json_upload(upload, sample):
    res = upload("valid_orders.json", sample("valid_orders.json"))
    assert res.status_code == 200
    body = res.json()
    assert (body["total"], body["success"], body["failed"]) == (3, 3, 0)
    first = body["results"][0]
    assert first["erp_reference"].startswith("ERP-")
    assert first["erp_payload"]["total_amount"] == "125.00"
    assert first["erp_payload"]["vendor"]["code"] == "ACME-CORP"


def test_valid_xml_upload(upload, sample):
    body = upload("valid_orders.xml", sample("valid_orders.xml")).json()
    assert statuses(body) == {"SUCCESS": 3}
    assert body["results"][0]["erp_payload"]["source_format"] == "xml"


def test_reupload_is_duplicate(upload, sample):
    upload("valid_orders.json", sample("valid_orders.json"))
    body = upload("valid_orders.json", sample("valid_orders.json")).json()
    assert statuses(body) == {"DUPLICATE": 3}
    assert "already been processed" in body["results"][0]["errors"][0]


def test_mixed_file(upload, sample):
    body = upload("mixed_orders.json", sample("mixed_orders.json")).json()
    assert statuses(body) == {"SUCCESS": 1, "INVALID": 3, "DUPLICATE": 1, "ERP_ERROR": 1}
    by_id = {}
    for r in body["results"]:
        by_id.setdefault(r["order_id"], []).append(r)
    assert by_id["PO-3001"][1]["status"] == "DUPLICATE"
    assert "more than once" in by_id["PO-3001"][1]["errors"][0]
    assert "credit limit" in by_id["PO-3004"][0]["errors"][0]
    assert set(by_id["PO-3003"][0]["errors"]) == {"supplier: must not be empty", "unit_price: is required"}


def test_invalid_xml_orders(upload, sample):
    body = upload("invalid_orders.xml", sample("invalid_orders.xml")).json()
    assert statuses(body) == {"INVALID": 4}
    assert body["results"][1]["errors"] == ["product: is required"]


def test_failed_order_can_be_resubmitted(upload):
    bad = {"order_id": "PO-9", "supplier": "A", "product": "B", "quantity": 0, "unit_price": 1}
    good = {**bad, "quantity": 1}
    assert upload("a.json", json.dumps(bad).encode()).json()["results"][0]["status"] == "INVALID"
    assert upload("b.json", json.dumps(good).encode()).json()["results"][0]["status"] == "SUCCESS"


def test_unsupported_extension(upload):
    res = upload("orders.txt", b"hello")
    assert res.status_code == 415


def test_file_too_large(upload):
    res = upload("big.json", b" " * (1024 * 1024 + 1))
    assert res.status_code == 413


def test_empty_file(upload):
    assert upload("empty.json", b"").status_code == 400


def test_malformed_json(upload):
    res = upload("bad.json", b"{oops")
    assert res.status_code == 400
    assert "Invalid JSON" in res.json()["detail"]


def test_empty_order_list(upload):
    assert upload("none.json", b"[]").status_code == 400


def test_xxe_upload_rejected(upload):
    xxe = b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><orders><order><order_id>&e;</order_id></order></orders>'
    res = upload("evil.xml", xxe)
    assert res.status_code == 400
    assert "Unsafe XML" in res.json()["detail"]


def test_history_and_stats(client, upload, sample):
    upload("valid_orders.json", sample("valid_orders.json"))
    upload("mixed_orders.json", sample("mixed_orders.json"))

    history = client.get("/api/uploads").json()
    assert [h["filename"] for h in history] == ["mixed_orders.json", "valid_orders.json"]
    assert history[0]["success_count"] == 1 and history[0]["failure_count"] == 5

    stats = client.get("/api/stats").json()
    assert stats == {
        "uploads": 2,
        "total_orders": 9,
        "success": 4,
        "invalid": 3,
        "duplicate": 1,
        "erp_error": 1,
        "failed": 5,
    }

    detail = client.get(f"/api/uploads/{history[0]['id']}").json()
    assert len(detail["results"]) == 6
    assert client.get("/api/uploads/999").status_code == 404
