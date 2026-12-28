from typing import Any, Literal, TypedDict

from langchain_core.documents import Document
from pydantic import BaseModel, Field


class RouteDecision(BaseModel):
    """Decides whether a user message needs the IT support KB or a direct reply."""

    destination: Literal["kb", "direct"] = Field(
        description=(
            "Choose 'kb' for IT support, company policies, VPN, passwords, MFA, "
            "software, hardware, troubleshooting, or vendor outage questions. "
            "Choose 'direct' only for greetings, thanks, or casual small talk."
        )
    )
    reasoning: str = Field(
        default="",
        description="Brief one-sentence explanation of the routing decision.",
    )


class GradeDecision(BaseModel):
    """Binary evidence-quality grade for retrieved KB or web snippets."""

    grade: Literal["good", "weak"] = Field(
        description=(
            "Choose 'good' if the evidence directly and sufficiently answers the question. "
            "Choose 'weak' if the evidence is irrelevant, outdated, incomplete, or misses the question."
        )
    )
    reasoning: str = Field(
        default="",
        description="Brief explanation of why the evidence is good or weak.",
    )


class RewriteResult(BaseModel):
    """Improved search query after weak retrieval."""

    rewritten_query: str = Field(
        description="A sharper, keyword-rich IT support search query preserving the user's intent."
    )


class AgentState(TypedDict, total=False):
    """Shared state passed through the LangGraph Agentic RAG workflow."""

    question: str
    search_query: str
    route: str
    kb_docs: list[Document]
    kb_grade: str
    web_results: list[dict[str, Any]]
    web_grade: str
    retries: int
    answer: str
    source_used: str
    citations: list[dict[str, str]]
    trace: list[str]
    fatal_error: str | None
    rewrite_changed: bool
