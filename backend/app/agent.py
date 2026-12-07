"""The agent: a LangGraph state machine.

    classify -> decide -> (act -> decide)* -> draft -> guard -> END

- `decide` asks the model for a structured Action (tool call or finish).
- `act` runs the tool through a registry; unknown tools and bad arguments become observations, not crashes.
- The loop is capped at MAX_STEPS so a confused model cannot run forever.
- `guard` is deterministic code: it never trusts the model's own citations or confidence.
"""
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from .llm import LLMClient, LLMError, call_validated
from .schemas import Action, Classification, DraftOut
from .tools import run_tool, source_ids

MAX_STEPS = 4
LOW_CONFIDENCE = 0.5


class AgentState(TypedDict, total=False):
    email: dict
    classification: dict
    observations: list[dict]
    pending_action: dict
    steps: int
    draft: dict
    warnings: list[str]
    needs_human: bool
    trace: list[dict]


def build_agent(llm: LLMClient):
    def log(state: AgentState, node: str, detail: Any) -> list[dict]:
        return state.get("trace", []) + [{"node": node, "detail": detail}]

    def classify(state: AgentState) -> AgentState:
        cls = call_validated(llm.raw_classify, Classification, state["email"])
        return {
            "classification": cls.model_dump(),
            "observations": [],
            "steps": 0,
            "warnings": [],
            "trace": log(state, "classify", cls.model_dump()),
        }

    def decide(state: AgentState) -> AgentState:
        action = call_validated(llm.raw_action, Action, state["email"], state["classification"], state["observations"])
        return {"pending_action": action.model_dump(), "trace": log(state, "decide", action.model_dump())}

    def route_after_decide(state: AgentState) -> str:
        if state["pending_action"]["tool"] == "finish":
            return "draft"
        if state["steps"] >= MAX_STEPS:
            return "draft"
        return "act"

    def act(state: AgentState) -> AgentState:
        action = state["pending_action"]
        result = run_tool(action["tool"], action["args"])
        obs = {"tool": action["tool"], "args": action["args"], "result": result}
        return {
            "observations": state["observations"] + [obs],
            "steps": state["steps"] + 1,
            "trace": log(state, "act", obs),
        }

    def draft(state: AgentState) -> AgentState:
        out = call_validated(llm.raw_draft, DraftOut, state["email"], state["classification"], state["observations"])
        return {"draft": out.model_dump(), "trace": log(state, "draft", out.model_dump())}

    def guard(state: AgentState) -> AgentState:
        warnings = list(state["warnings"])
        needs_human = state["classification"]["needs_human"]
        d = state["draft"]

        if state["classification"]["category"] == "other":
            warnings.append("Category 'other': routed to a human")
            needs_human = True

        allowed: set[str] = set()
        for obs in state["observations"]:
            allowed |= source_ids(obs)
        unsupported = [c for c in d["cited_sources"] if c not in allowed]
        if unsupported:
            warnings.append(f"Draft cites sources that no tool returned: {', '.join(unsupported)}")
            needs_human = True

        if any("error" in o["result"] for o in state["observations"]):
            warnings.append("A tool returned an error")
            needs_human = True

        if state["pending_action"]["tool"] != "finish":
            warnings.append(f"Stopped after {MAX_STEPS} steps without finishing")
            needs_human = True

        if d["confidence"] < LOW_CONFIDENCE:
            warnings.append(f"Low confidence ({d['confidence']:.0%})")
            needs_human = True

        if not d["cited_sources"] and state["classification"]["category"] != "other":
            warnings.append("Reply is not grounded in any source")
            needs_human = True

        return {"warnings": warnings, "needs_human": needs_human, "trace": log(state, "guard", {"needs_human": needs_human, "warnings": warnings})}

    g = StateGraph(AgentState)
    g.add_node("classify", classify)
    g.add_node("decide", decide)
    g.add_node("act", act)
    g.add_node("draft", draft)
    g.add_node("guard", guard)
    g.set_entry_point("classify")
    g.add_edge("classify", "decide")
    g.add_conditional_edges("decide", route_after_decide, {"act": "act", "draft": "draft"})
    g.add_edge("act", "decide")
    g.add_edge("draft", "guard")
    g.add_edge("guard", END)
    return g.compile()


def run_agent(llm: LLMClient, email: dict) -> dict:
    graph = build_agent(llm)
    try:
        final = graph.invoke({"email": email, "trace": []})
    except LLMError as exc:
        return {
            "category": "other",
            "reply": "",
            "confidence": 0.0,
            "needs_human": True,
            "warnings": [f"Agent failed: {exc}"],
            "trace": [],
        }
    return {
        "category": final["classification"]["category"],
        "reply": final["draft"]["reply"],
        "confidence": final["draft"]["confidence"],
        "needs_human": final["needs_human"],
        "warnings": final["warnings"],
        "trace": final["trace"],
    }
