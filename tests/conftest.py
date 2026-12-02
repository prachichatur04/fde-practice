from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    from app.main import app

    with TestClient(app) as c:  # runs lifespan -> init_db()
        yield c


@pytest.fixture
def upload(client):
    def _upload(filename: str, content: bytes):
        return client.post("/api/uploads", files={"file": (filename, content)})

    return _upload


@pytest.fixture
def sample():
    def _read(name: str) -> bytes:
        return (SAMPLES / name).read_bytes()

    return _read
