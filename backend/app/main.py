import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from .agent import run_agent
from .db import get_conn, init_db
from .llm import LLMError, get_llm


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Email Triage Agent", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/emails")
def list_emails():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM emails ORDER BY email_id")]


@app.post("/api/emails/{email_id}/run")
def run_email(email_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM emails WHERE email_id = ?", (email_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Email not found")
    try:
        llm = get_llm()
    except LLMError as exc:
        raise HTTPException(503, str(exc))

    result = run_agent(llm, dict(row))
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO agent_runs (email_id, category, reply, confidence, needs_human, warnings, trace, model) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                email_id,
                result["category"],
                result["reply"],
                result["confidence"],
                int(result["needs_human"]),
                json.dumps(result["warnings"]),
                json.dumps(result["trace"]),
                llm.name,
            ),
        )
    return {"run_id": cur.lastrowid, "email_id": email_id, "model": llm.name, **result}


@app.get("/api/emails/{email_id}/runs")
def list_runs(email_id: int):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM agent_runs WHERE email_id = ? ORDER BY run_id", (email_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["warnings"] = json.loads(d["warnings"])
        d["trace"] = json.loads(d["trace"])
        d["needs_human"] = bool(d["needs_human"])
        out.append(d)
    return out
