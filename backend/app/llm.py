"""LLM layer: a deterministic mock (default, offline) and an OpenAI-compatible client.

The agent never uses raw model text. Each call returns a JSON string that is validated
against a Pydantic model, with retries, in `call_validated`.
"""
import json
import os
import re
from typing import Protocol, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .prompts import ACTION_SYSTEM, CLASSIFY_SYSTEM, DRAFT_SYSTEM
from .schemas import Action, Classification, DraftOut

T = TypeVar("T", bound=BaseModel)
MAX_ATTEMPTS = 3


class LLMError(Exception):
    pass


class LLMClient(Protocol):
    name: str

    def raw_classify(self, email: dict) -> str: ...

    def raw_action(self, email: dict, classification: dict, observations: list[dict]) -> str: ...

    def raw_draft(self, email: dict, classification: dict, observations: list[dict]) -> str: ...


def call_validated(fn, model: Type[T], *args) -> T:
    """Call the model, validate its JSON against `model`, retry on malformed output."""
    last = None
    for _ in range(MAX_ATTEMPTS):
        raw = fn(*args)
        try:
            return model.model_validate_json(raw)
        except ValidationError as exc:
            last = exc
    raise LLMError(f"Invalid structured output after {MAX_ATTEMPTS} attempts for {model.__name__}: {last}")


class MockLLM:
    """Rule-based stand-in so the whole agent runs and is testable without an API key."""

    name = "mock"

    def raw_classify(self, email: dict) -> str:
        text = f"{email['subject']} {email['body']}"
        order = re.search(r"ORD-\d+", text)
        sku = re.search(r"SKU-[A-Z]+-\d+", text)
        lowered = text.lower()
        angry = any(w in lowered for w in ("refund", "manager", "unacceptable", "third time", "legal"))
        if angry:
            category = "other"
        elif order or ("order" in lowered and "where" in lowered):
            category = "order_status"
        elif sku or "in stock" in lowered or "available" in lowered:
            category = "stock_inquiry"
        elif any(w in lowered for w in ("return", "warranty", "policy", "shipping", "payment")):
            category = "policy_question"
        else:
            category = "other"
        return json.dumps(
            {
                "category": category,
                "order_id": order.group(0) if order else None,
                "sku": sku.group(0) if sku else None,
                "needs_human": angry or category == "other",
            }
        )

    def raw_action(self, email: dict, classification: dict, observations: list[dict]) -> str:
        done = {o["tool"] for o in observations}
        cat = classification["category"]
        if cat == "order_status" and classification.get("order_id") and "lookup_order" not in done:
            return json.dumps({"tool": "lookup_order", "args": {"order_id": classification["order_id"]}, "reason": "Need the order status"})
        if cat == "stock_inquiry" and classification.get("sku") and "check_stock" not in done:
            return json.dumps({"tool": "check_stock", "args": {"sku": classification["sku"]}, "reason": "Need current stock"})
        if cat == "policy_question" and "search_kb" not in done:
            return json.dumps({"tool": "search_kb", "args": {"query": f"{email['subject']} {email['body']}"}, "reason": "Need the policy text"})
        return json.dumps({"tool": "finish", "args": {}, "reason": "Enough information, or cannot proceed"})

    def raw_draft(self, email: dict, classification: dict, observations: list[dict]) -> str:
        good = [o for o in observations if "error" not in o["result"]]
        if not good:
            if classification["category"] == "order_status" and not classification.get("order_id"):
                reply = "Thanks for writing. Could you share your order number (it looks like ORD-1234) so we can check it?"
                return json.dumps({"reply": reply, "cited_sources": [], "confidence": 0.6})
            return json.dumps({"reply": "Thanks for your message. A member of our team will get back to you shortly.", "cited_sources": [], "confidence": 0.3})
        obs = good[0]
        data = obs["result"]["data"]
        if obs["tool"] == "lookup_order":
            reply = f"Order {data['order_id']} is {data['status']} with an estimated date of {data['eta']}. Items: {data['items']}."
            return json.dumps({"reply": reply, "cited_sources": [data["order_id"]], "confidence": 0.9})
        if obs["tool"] == "check_stock":
            reply = (
                f"We have {data['quantity']} units of {data['name']} in stock."
                if data["quantity"] > 0
                else f"{data['name']} is currently out of stock."
            )
            return json.dumps({"reply": reply, "cited_sources": [data["sku"]], "confidence": 0.9})
        top = data["hits"][0]
        return json.dumps({"reply": f"{top['title']}: {top['body']}", "cited_sources": [top["article_id"]], "confidence": 0.85})


class OpenAICompatLLM:
    """Any OpenAI-compatible chat completions endpoint. Set LLM_PROVIDER=openai. Not exercised in the tests."""

    def __init__(self):
        self.base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.api_key = os.environ.get("OPENAI_API_KEY", "")
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
        self.name = self.model
        if not self.api_key:
            raise LLMError("OPENAI_API_KEY is not set")

    def _json_call(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=60,
        )
        if resp.status_code != 200:
            raise LLMError(f"LLM request failed with status {resp.status_code}")
        return resp.json()["choices"][0]["message"]["content"]

    def raw_classify(self, email: dict) -> str:
        return self._json_call(CLASSIFY_SYSTEM, f"Subject: {email['subject']}\nBody: {email['body']}")

    def raw_action(self, email: dict, classification: dict, observations: list[dict]) -> str:
        return self._json_call(
            ACTION_SYSTEM,
            f"Email: {email['subject']} / {email['body']}\nClassification: {json.dumps(classification)}\n"
            f"Observations so far: {json.dumps(observations)}",
        )

    def raw_draft(self, email: dict, classification: dict, observations: list[dict]) -> str:
        return self._json_call(
            DRAFT_SYSTEM,
            f"Email: {email['subject']} / {email['body']}\nObservations: {json.dumps(observations)}",
        )


def get_llm() -> LLMClient:
    if os.environ.get("LLM_PROVIDER", "mock").lower() == "openai":
        return OpenAICompatLLM()
    return MockLLM()
