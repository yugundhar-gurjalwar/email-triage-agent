import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    from app.db import init_db

    init_db()


@pytest.fixture()
def client(db):
    from app.main import app

    with TestClient(app) as c:
        yield c


def email(subject: str, body: str) -> dict:
    return {"email_id": 0, "sender": "t@example.com", "subject": subject, "body": body}
