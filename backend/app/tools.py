"""Tools the agent may call. Each returns {'source_id', 'data'} or {'error'}; none ever raises."""
import math
import re
from collections import Counter

from .db import get_conn


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def lookup_order(order_id: str) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if not row:
        return {"error": f"Order {order_id} not found"}
    return {"source_id": row["order_id"], "data": dict(row)}


def check_stock(sku: str) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE sku = ?", (sku,)).fetchone()
    if not row:
        return {"error": f"Product {sku} not found"}
    return {"source_id": row["sku"], "data": dict(row)}


def search_kb(query: str, top_k: int = 2) -> dict:
    """Retrieval over the knowledge base using TF-IDF cosine similarity (Phase 2 swaps in embeddings)."""
    with get_conn() as conn:
        docs = [dict(r) for r in conn.execute("SELECT * FROM kb_articles")]
    if not docs:
        return {"error": "Knowledge base is empty"}
    doc_tokens = [_tokens(d["title"] + " " + d["body"]) for d in docs]
    n = len(docs)
    df = Counter(t for toks in doc_tokens for t in set(toks))
    idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}

    def vec(tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        return {t: tf[t] * idf.get(t, 0.0) for t in tf}

    def cosine(a: dict, b: dict) -> float:
        dot = sum(a[t] * b.get(t, 0.0) for t in a)
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    q = vec(_tokens(query))
    scored = sorted(((cosine(q, vec(t)), d) for t, d in zip(doc_tokens, docs)), key=lambda x: x[0], reverse=True)
    hits = [{"article_id": d["article_id"], "title": d["title"], "body": d["body"], "score": round(s, 3)} for s, d in scored[:top_k] if s > 0]
    if not hits:
        return {"error": "No relevant knowledge base article found"}
    return {"source_id": hits[0]["article_id"], "data": {"hits": hits}}


TOOL_REGISTRY = {"lookup_order": lookup_order, "check_stock": check_stock, "search_kb": search_kb}


def run_tool(name: str, args: dict) -> dict:
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'"}
    try:
        return fn(**args)
    except TypeError as exc:  # wrong or missing arguments from the model
        return {"error": f"Bad arguments for {name}: {exc}"}


def source_ids(observation: dict) -> set[str]:
    """All ids a draft is allowed to cite from one tool observation."""
    result = observation.get("result", {})
    ids = set()
    if "source_id" in result:
        ids.add(result["source_id"])
    for hit in result.get("data", {}).get("hits", []) if isinstance(result.get("data"), dict) else []:
        ids.add(hit["article_id"])
    return ids
