"""Contracts the LLM must satisfy. Every model response is validated against these before use."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Category = Literal["order_status", "stock_inquiry", "policy_question", "other"]
ToolName = Literal["lookup_order", "check_stock", "search_kb", "finish"]


class Classification(BaseModel):
    category: Category
    order_id: Optional[str] = Field(default=None, pattern=r"^ORD-\d+$")
    sku: Optional[str] = Field(default=None, pattern=r"^SKU-[A-Z]+-\d+$")
    needs_human: bool = False


class Action(BaseModel):
    """One step the agent decides to take: call a tool, or finish."""

    tool: ToolName
    args: dict = Field(default_factory=dict)
    reason: str = Field(min_length=1, max_length=300)


class DraftOut(BaseModel):
    reply: str = Field(min_length=1)
    cited_sources: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
