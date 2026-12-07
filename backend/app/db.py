"""SQLite access. Stands in for the company's ERP/CRM: orders, stock, knowledge base, inbox."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


def db_path() -> str:
    default = Path(__file__).resolve().parent.parent / "data" / "app.db"
    return os.environ.get("DB_PATH", str(default))


@contextmanager
def get_conn():
    Path(db_path()).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path())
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


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer TEXT NOT NULL,
    status   TEXT NOT NULL CHECK (status IN ('processing','shipped','delayed','delivered')),
    eta      TEXT,
    items    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    sku      TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    price    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kb_articles (
    article_id TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    body       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS emails (
    email_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    sender    TEXT NOT NULL,
    subject   TEXT NOT NULL,
    body      TEXT NOT NULL
);
-- Append-only: each agent run is a new row with its full trace, so every decision is auditable.
CREATE TABLE IF NOT EXISTS agent_runs (
    run_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id     INTEGER NOT NULL REFERENCES emails(email_id),
    category     TEXT NOT NULL,
    reply        TEXT NOT NULL,
    confidence   REAL NOT NULL,
    needs_human  INTEGER NOT NULL,
    warnings     TEXT NOT NULL,
    trace        TEXT NOT NULL,
    model        TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def init_db() -> None:
    from .seed import seed_if_empty

    with get_conn() as conn:
        conn.executescript(SCHEMA)
        seed_if_empty(conn)
