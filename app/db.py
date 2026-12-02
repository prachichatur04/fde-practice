import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS uploads (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    filename      TEXT NOT NULL,
    file_type     TEXT NOT NULL CHECK (file_type IN ('json', 'xml')),
    total_orders  INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_results (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id     INTEGER NOT NULL REFERENCES uploads(id),
    order_id      TEXT,
    status        TEXT NOT NULL CHECK (status IN ('SUCCESS', 'INVALID', 'DUPLICATE', 'ERP_ERROR')),
    errors        TEXT,
    erp_payload   TEXT,
    erp_reference TEXT,
    created_at    TEXT NOT NULL
);

-- Duplicate guard: an order_id can only be successfully processed once.
CREATE UNIQUE INDEX IF NOT EXISTS ux_order_success
    ON order_results(order_id) WHERE status = 'SUCCESS';

CREATE INDEX IF NOT EXISTS ix_order_results_upload ON order_results(upload_id);
"""


@contextmanager
def connect():
    path = Path(config.db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def create_upload(conn, filename: str, file_type: str, created_at: str) -> int:
    cur = conn.execute(
        "INSERT INTO uploads (filename, file_type, created_at) VALUES (?, ?, ?)",
        (filename, file_type, created_at),
    )
    return cur.lastrowid


def finalize_upload(conn, upload_id: int, total: int, success: int, failed: int) -> None:
    conn.execute(
        "UPDATE uploads SET total_orders = ?, success_count = ?, failure_count = ? WHERE id = ?",
        (total, success, failed, upload_id),
    )


def order_already_succeeded(conn, order_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM order_results WHERE order_id = ? AND status = 'SUCCESS' LIMIT 1",
        (order_id,),
    ).fetchone()
    return row is not None


def insert_result(conn, upload_id: int, result: dict, created_at: str) -> None:
    conn.execute(
        """INSERT INTO order_results
           (upload_id, order_id, status, errors, erp_payload, erp_reference, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            upload_id,
            result.get("order_id"),
            result["status"],
            json.dumps(result.get("errors") or []),
            json.dumps(result["erp_payload"]) if result.get("erp_payload") else None,
            result.get("erp_reference"),
            created_at,
        ),
    )


def list_uploads(limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM uploads ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_upload(upload_id: int) -> dict | None:
    with connect() as conn:
        upload = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
        if upload is None:
            return None
        rows = conn.execute(
            "SELECT * FROM order_results WHERE upload_id = ? ORDER BY id", (upload_id,)
        ).fetchall()
    results = []
    for r in rows:
        item = dict(r)
        item["errors"] = json.loads(item["errors"]) if item["errors"] else []
        item["erp_payload"] = json.loads(item["erp_payload"]) if item["erp_payload"] else None
        results.append(item)
    return {**dict(upload), "results": results}


def get_stats() -> dict:
    with connect() as conn:
        row = conn.execute(
            """SELECT
                 (SELECT COUNT(*) FROM uploads)                       AS uploads,
                 COUNT(*)                                             AS total_orders,
                 COALESCE(SUM(status = 'SUCCESS'), 0)                 AS success,
                 COALESCE(SUM(status = 'INVALID'), 0)                 AS invalid,
                 COALESCE(SUM(status = 'DUPLICATE'), 0)               AS duplicate,
                 COALESCE(SUM(status = 'ERP_ERROR'), 0)               AS erp_error
               FROM order_results"""
        ).fetchone()
    stats = dict(row)
    stats["failed"] = stats["invalid"] + stats["duplicate"] + stats["erp_error"]
    return stats
