import json

import pytest

from app.agent import MAX_STEPS, run_agent
from app.llm import LLMError, MockLLM, call_validated
from app.schemas import Classification
from tests.conftest import email


def nodes(result):
    return [t["node"] for t in result["trace"]]


def test_order_status_is_grounded_in_tool_result(db):
    r = run_agent(MockLLM(), email("Where is my order?", "Status of ORD-1001 please"))
    assert r["category"] == "order_status"
    assert nodes(r) == ["classify", "decide", "act", "decide", "draft", "guard"]
    assert "shipped" in r["reply"] and "ORD-1001" in r["reply"]
    assert r["needs_human"] is False and r["warnings"] == []


def test_stock_inquiry_in_and_out_of_stock(db):
    ok = run_agent(MockLLM(), email("Stock", "Do you have SKU-HX-200?"))
    assert "42 units" in ok["reply"] and ok["needs_human"] is False
    out = run_agent(MockLLM(), email("Stock", "Is SKU-GL-310 available?"))
    assert "out of stock" in out["reply"]


def test_policy_question_uses_retrieval(db):
    r = run_agent(MockLLM(), email("Returns", "What is your return policy if goods arrive damaged?"))
    assert r["category"] == "policy_question"
    assert "30 days" in r["reply"] and r["needs_human"] is False


def test_angry_customer_goes_to_a_human(db):
    r = run_agent(MockLLM(), email("Unacceptable", "Third time! I want a refund and a manager."))
    assert r["category"] == "other" and r["needs_human"] is True


def test_missing_order_number_asks_and_escalates(db):
    r = run_agent(MockLLM(), email("Order status", "Hello, where is my order?"))
    assert "order number" in r["reply"]
    assert r["needs_human"] is True
    assert any("not grounded" in w for w in r["warnings"])


class Looper(MockLLM):
    """A confused model that never decides to finish."""

    def raw_action(self, email, classification, observations):
        return json.dumps({"tool": "check_stock", "args": {"sku": "SKU-HX-200"}, "reason": "again"})


def test_runaway_loop_is_capped_and_escalated(db):
    r = run_agent(Looper(), email("Stock", "Do you have SKU-HX-200?"))
    assert nodes(r).count("act") == MAX_STEPS
    assert r["needs_human"] is True
    assert any("without finishing" in w for w in r["warnings"])


class Hallucinator(MockLLM):
    """Cites a source that no tool returned."""

    def raw_draft(self, email, classification, observations):
        return json.dumps({"reply": "Shipped yesterday.", "cited_sources": ["ORD-7777"], "confidence": 0.99})


def test_unsupported_citation_is_flagged_even_when_model_is_confident(db):
    r = run_agent(Hallucinator(), email("Where is my order?", "Status of ORD-1001 please"))
    assert r["needs_human"] is True
    assert any("no tool returned" in w for w in r["warnings"])


class WrongTool(MockLLM):
    def raw_action(self, email, classification, observations):
        if observations:
            return json.dumps({"tool": "finish", "args": {}, "reason": "done"})
        return json.dumps({"tool": "lookup_order", "args": {"order_id": "ORD-9999"}, "reason": "try"})


def test_tool_error_becomes_an_observation_and_escalates(db):
    r = run_agent(WrongTool(), email("Where is my order?", "Status of ORD-1001 please"))
    assert r["needs_human"] is True
    assert any("tool returned an error" in w for w in r["warnings"])


class LowConfidence(MockLLM):
    def raw_draft(self, email, classification, observations):
        data = json.loads(super().raw_draft(email, classification, observations))
        data["confidence"] = 0.2
        return json.dumps(data)


def test_low_confidence_escalates(db):
    r = run_agent(LowConfidence(), email("Where is my order?", "Status of ORD-1001 please"))
    assert r["needs_human"] is True and any("Low confidence" in w for w in r["warnings"])


class Flaky(MockLLM):
    def __init__(self, bad):
        self.bad = list(bad)
        self.calls = 0

    def raw_classify(self, email):
        self.calls += 1
        if self.bad:
            return self.bad.pop(0)
        return super().raw_classify(email)


def test_invalid_json_is_retried_then_succeeds():
    llm = Flaky(["not json", '{"category": "weird"}'])
    cls = call_validated(llm.raw_classify, Classification, email("Where", "ORD-1001"))
    assert llm.calls == 3 and cls.category == "order_status"


def test_gives_up_after_max_attempts():
    llm = Flaky(["{}", "{}", "{}", "{}"])
    with pytest.raises(LLMError):
        call_validated(llm.raw_classify, Classification, email("x", "y"))


def test_agent_failure_returns_escalation_instead_of_crashing(db):
    class Broken(MockLLM):
        def raw_classify(self, email):
            return "garbage"

    r = run_agent(Broken(), email("Where is my order?", "ORD-1001"))
    assert r["needs_human"] is True and r["reply"] == "" and "Agent failed" in r["warnings"][0]
