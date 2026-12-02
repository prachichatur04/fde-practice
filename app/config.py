import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"

MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", 1024 * 1024))  # 1 MB
MAX_ORDERS_PER_FILE = int(os.getenv("MAX_ORDERS_PER_FILE", 500))


def db_path() -> str:
    """Read at call time so tests can point DB_PATH at a temp file."""
    return os.getenv("DB_PATH", str(BASE_DIR / "data" / "portal.db"))
