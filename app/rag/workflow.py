from functools import lru_cache
from typing import Any

from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langchain_tavily import TavilySearch
from langgraph.graph import END, START, StateGraph

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.state import AgentState, GradeDecision, RewriteResult, RouteDecision
from app.rag.vectorstore import retrieve_kb

logger = get_logger(__name__)

FATAL_ERROR_MARKERS = (
    "credit_balance_exhausted",
    "insufficient_quota",
    "invalid_api_key",
    "authenticationerror",
    "incorrect api key",
    "invalid api key",
)


def _classify_fatal_error(exc: Exception) -> str | None:
    """Return a clear user-facing message for non-retryable API/quota errors."""
    name = exc.__class__.__name__.lower()
    text = str(exc).lower()
    if any(marker in text or marker in name for marker in FATAL_ERROR_MARKERS):
        if "credit_balance_exhausted" in text or "insufficient_quota" in text:
            return (
                "The configured LLM/embedding API key has **no credits remaining** (`credit_balance_exhausted`).\n\n"
                "**How to fix:**\n"
                "- Configure a valid `GROQ_API_KEY` (recommended, free tier) or add OpenAI billing credits in `.env`.\n"
                "- Run `python ingest_sample_kb.py` to index the sample company KB into Pinecone."
            )
        return (
            "The configured API key was rejected (`authentication error`).\n\n"
            "**How to fix:**\n"
            "- Double-check `GROQ_API_KEY` (or `OPENAI_API_KEY`) in `.env` and restart the server."
        )
    return None


@lru_cache
def get_llm() -> BaseChatModel:
    settings = get_settings()
    if settings.groq_api_key:
        from langchain_groq import ChatGroq

        logger.info("Using Groq LLM model='%s'", settings.groq_model)
        return ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            temperature=0,
            max_retries=0,
            timeout=20,
        )
    if settings.openai_api_key:
        from langchain_openai import ChatOpenAI

        logger.info("Using OpenAI LLM model='%s'", settings.openai_model)
        return ChatOpenAI(
            model=settings.openai_model,
            openai_api_key=settings.openai_api_key,
            temperature=0,
            max_retries=0,
            request_timeout=15,
        )
    raise RuntimeError("Neither GROQ_API_KEY nor OPENAI_API_KEY is configured in .env")


def _format_kb_context(docs: list[Document]) -> str:
    if not docs:
        return "No internal documents retrieved."
    parts: list[str] = []
    for idx, doc in enumerate(docs, start=1):
        source = doc.metadata.get("source", "company_kb")
        page = doc.metadata.get("page")
        label = f"{source} (page {page + 1})" if isinstance(page, int) else str(source)
        parts.append(f"[{idx}] Source: {label}\n{doc.page_content}")
    return "\n\n".join(parts)


def _format_web_context(results: list[dict[str, Any]]) -> str:
    if not results:
        return "No web search results retrieved."
    parts: list[str] = []
    for idx, item in enumerate(results, start=1):
        title = item.get("title") or "Web result"
        url = item.get("url") or ""
        content = item.get("content") or ""
        parts.append(f"[{idx}] {title}\nURL: {url}\n{content}")
    return "\n\n".join(parts)


def _kb_citations(docs: list[Document]) -> list[dict[str, str]]:
    seen: set[str] = set()
    citations: list[dict[str, str]] = []
    for doc in docs:
        source = str(doc.metadata.get("filename") or doc.metadata.get("source") or "company_kb")
        page = doc.metadata.get("page")
        title = f"{source} (p. {page + 1})" if isinstance(page, int) else source
        if title in seen:
            continue
        seen.add(title)
        citations.append(
            {
                "type": "private_kb",
                "title": title,
                "url": "",
                "snippet": doc.page_content[:220].replace("\n", " ").strip(),
            }
        )
    return citations


def _web_citations(results: list[dict[str, Any]]) -> list[dict[str, str]]:
    citations: list[dict[str, str]] = []
    for item in results:
        citations.append(
            {
                "type": "web_search",
                "title": str(item.get("title") or "External web source"),
                "url": str(item.get("url") or ""),
                "snippet": str(item.get("content") or "")[:220].replace("\n", " ").strip(),
            }
        )
    return citations


def _append_trace(state: AgentState, message: str) -> list[str]:
    return [*state.get("trace", []), message]


# ---------------------------------------------------------------------------
# Graph nodes
# ---------------------------------------------------------------------------


def route_question(state: AgentState) -> dict[str, Any]:
    question = state["question"].strip()
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are a router for NovaRetail's Enterprise IT Support Copilot. "
                "Route greetings, thanks, or simple casual chat to 'direct'. "
                "Route ANY IT support, company policy, VPN, password, MFA, software, "
                "laptop, email, Teams, outage, or technical question to 'kb'.",
            ),
            ("human", "{question}"),
        ]
    )
    destination = "kb"
    try:
        structured = get_llm().with_structured_output(RouteDecision)
        decision: RouteDecision = (prompt | structured).invoke({"question": question})
        destination = decision.destination
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            logger.error("Router hit fatal API error: %s", exc)
            return {
                "fatal_error": fatal,
                "trace": _append_trace(state, f"Router → error ({exc.__class__.__name__})"),
            }
        logger.warning("Router failed, defaulting to 'kb': %s", exc)

    label = "KB" if destination == "kb" else "DIRECT"
    return {
        "route": destination,
        "search_query": question,
        "retries": state.get("retries", 0),
        "fatal_error": None,
        "trace": _append_trace(state, f"Router → {label}"),
    }


def generate_direct(state: AgentState) -> dict[str, Any]:
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are NovaRetail's friendly Enterprise IT Support Copilot. "
                "Reply briefly and helpfully to the user's greeting or casual message, "
                "and let them know you can help with VPN, passwords, MFA, software installs, "
                "laptop troubleshooting, and IT policies.",
            ),
            ("human", "{question}"),
        ]
    )
    try:
        response = (prompt | get_llm()).invoke({"question": state["question"]})
        answer = str(response.content).strip()
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            return {
                "answer": fatal,
                "source_used": "error",
                "citations": [],
                "trace": _append_trace(state, f"Answer generation → error ({exc.__class__.__name__})"),
            }
        raise
    return {
        "answer": answer,
        "source_used": "direct",
        "citations": [],
        "trace": _append_trace(state, "Answer generation → DIRECT"),
    }


def retrieve_private_kb(state: AgentState) -> dict[str, Any]:
    query = state.get("search_query") or state["question"]
    try:
        docs = retrieve_kb(query)
        trace_msg = f"Private KB retrieval → {len(docs)} chunks"
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            logger.error("KB retrieval hit fatal API error: %s", exc)
            return {
                "kb_docs": [],
                "fatal_error": fatal,
                "trace": _append_trace(state, f"Private KB retrieval → error ({exc.__class__.__name__})"),
            }
        logger.exception("Private KB retrieval failed: %s", exc)
        docs = []
        trace_msg = f"Private KB retrieval → error ({exc.__class__.__name__})"
    return {
        "kb_docs": docs,
        "trace": _append_trace(state, trace_msg),
    }


def grade_kb_evidence(state: AgentState) -> dict[str, Any]:
    docs = state.get("kb_docs", [])
    if not docs:
        return {
            "kb_grade": "weak",
            "trace": _append_trace(state, "KB evidence grade → WEAK (no chunks)"),
        }

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are a strict evidence grader for NovaRetail IT Support. "
                "Given the employee's question and retrieved internal KB chunks, decide "
                "whether the chunks contain specific, accurate, and up-to-date information "
                "to answer the question.\n"
                "- Return 'good' ONLY if the internal KB directly and concretely answers the question.\n"
                "- Return 'weak' if the question asks for 'latest', 'current', 'live', 'today', "
                "real-time status, breaking vendor incidents, or active outages (even if the KB "
                "mentions checking a status portal — pointing to a portal is NOT the latest guidance).",
            ),
            (
                "human",
                "Question: {question}\n\nRetrieved Internal KB:\n{context}",
            ),
        ]
    )
    grade = "weak"
    try:
        structured = get_llm().with_structured_output(GradeDecision)
        decision: GradeDecision = (prompt | structured).invoke(
            {"question": state["question"], "context": _format_kb_context(docs)}
        )
        grade = decision.grade
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            return {
                "kb_grade": "weak",
                "fatal_error": fatal,
                "trace": _append_trace(state, f"KB evidence grade → error ({exc.__class__.__name__})"),
            }
        logger.warning("KB grading failed, defaulting to 'weak': %s", exc)

    return {
        "kb_grade": grade,
        "trace": _append_trace(state, f"KB evidence grade → {grade.upper()}"),
    }


def generate_from_kb(state: AgentState) -> dict[str, Any]:
    docs = state.get("kb_docs", [])
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are NovaRetail's Enterprise IT Support Copilot. "
                "Answer the employee's question accurately and concisely using ONLY "
                "the provided internal company knowledge base context. "
                "Do not invent policies, URLs, or steps not supported by the context. "
                "Format steps clearly using bullet points or numbered lists.",
            ),
            (
                "human",
                "Question: {question}\n\nInternal KB Context:\n{context}",
            ),
        ]
    )
    try:
        response = (prompt | get_llm()).invoke(
            {"question": state["question"], "context": _format_kb_context(docs)}
        )
        answer = str(response.content).strip()
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            return {
                "answer": fatal,
                "source_used": "error",
                "citations": [],
                "trace": _append_trace(state, f"Answer generation → error ({exc.__class__.__name__})"),
            }
        raise
    return {
        "answer": answer,
        "source_used": "private_kb",
        "citations": _kb_citations(docs),
        "trace": _append_trace(state, "Answer generation → PRIVATE KB"),
    }


def web_search(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    query = state.get("search_query") or state["question"]
    if not settings.tavily_api_key:
        return {
            "web_results": [],
            "trace": _append_trace(state, "Tavily search → skipped (missing API key)"),
        }

    results: list[dict[str, Any]] = []
    try:
        tool = TavilySearch(
            max_results=4,
            tavily_api_key=settings.tavily_api_key,
        )
        raw = tool.invoke({"query": query})
        if isinstance(raw, dict):
            raw_results = raw.get("results", [])
            if isinstance(raw_results, list):
                results = [item for item in raw_results if isinstance(item, dict)]
        elif isinstance(raw, list):
            results = [item for item in raw if isinstance(item, dict)]
        trace_msg = f"Tavily web search → {len(results)} results"
    except Exception as exc:
        logger.exception("Tavily web search failed: %s", exc)
        trace_msg = f"Tavily web search → error ({exc.__class__.__name__})"

    return {
        "web_results": results,
        "trace": _append_trace(state, trace_msg),
    }


def grade_web_evidence(state: AgentState) -> dict[str, Any]:
    results = state.get("web_results", [])
    if not results:
        return {
            "web_grade": "weak",
            "trace": _append_trace(state, "Web evidence grade → WEAK (no results)"),
        }

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are an evidence grader for IT support. "
                "Decide whether these public web search snippets provide relevant, "
                "actionable evidence to answer the employee's question. "
                "Return 'good' if sufficient, otherwise 'weak'.",
            ),
            (
                "human",
                "Question: {question}\n\nWeb Search Results:\n{context}",
            ),
        ]
    )
    grade = "weak"
    try:
        structured = get_llm().with_structured_output(GradeDecision)
        decision: GradeDecision = (prompt | structured).invoke(
            {"question": state["question"], "context": _format_web_context(results)}
        )
        grade = decision.grade
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            return {
                "web_grade": "weak",
                "fatal_error": fatal,
                "trace": _append_trace(state, f"Web evidence grade → error ({exc.__class__.__name__})"),
            }
        logger.warning("Web grading failed, defaulting to 'weak': %s", exc)

    return {
        "web_grade": grade,
        "trace": _append_trace(state, f"Web evidence grade → {grade.upper()}"),
    }


def generate_from_web(state: AgentState) -> dict[str, Any]:
    results = state.get("web_results", [])
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are NovaRetail's Enterprise IT Support Copilot. "
                "Internal company KB evidence was insufficient, so answer using ONLY "
                "the provided public web search results.\n"
                "Start your response with a clear short warning note that this guidance "
                "comes from **external public sources** and should be verified against "
                "internal IT policies before making security or system changes.",
            ),
            (
                "human",
                "Question: {question}\n\nWeb Search Results:\n{context}",
            ),
        ]
    )
    try:
        response = (prompt | get_llm()).invoke(
            {"question": state["question"], "context": _format_web_context(results)}
        )
        answer = str(response.content).strip()
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            return {
                "answer": fatal,
                "source_used": "error",
                "citations": [],
                "trace": _append_trace(state, f"Answer generation → error ({exc.__class__.__name__})"),
            }
        raise
    return {
        "answer": answer,
        "source_used": "web_search",
        "citations": _web_citations(results),
        "trace": _append_trace(state, "Answer generation → WEB SEARCH"),
    }


def rewrite_query(state: AgentState) -> dict[str, Any]:
    current_query = state.get("search_query") or state["question"]
    retries = state.get("retries", 0) + 1
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Rewrite the user's IT support question into a clearer, more specific "
                "search query for an enterprise IT knowledge base. "
                "Include likely technical keywords (e.g. Microsoft Teams, VPN, MFA, Outlook, "
                "Windows/macOS) without changing the user's core issue.",
            ),
            ("human", "Original question: {question}\nPrevious query: {query}"),
        ]
    )
    new_query = current_query
    try:
        structured = get_llm().with_structured_output(RewriteResult)
        result: RewriteResult = (prompt | structured).invoke(
            {"question": state["question"], "query": current_query}
        )
        new_query = result.rewritten_query.strip() or current_query
    except Exception as exc:
        fatal = _classify_fatal_error(exc)
        if fatal:
            return {
                "fatal_error": fatal,
                "retries": retries,
                "rewrite_changed": False,
                "trace": _append_trace(state, f"Query rewrite → error ({exc.__class__.__name__})"),
            }
        logger.warning("Query rewrite failed: %s", exc)

    changed = new_query.lower() != current_query.lower()
    return {
        "search_query": new_query,
        "retries": retries,
        "rewrite_changed": changed,
        "trace": _append_trace(
            state,
            f"Query rewrite (retry {retries}) → \"{new_query}\""
            if changed
            else f"Query rewrite skipped (unchanged)",
        ),
    }


def generate_error(state: AgentState) -> dict[str, Any]:
    return {
        "answer": state.get("fatal_error")
        or "An upstream API error prevented completing this request.",
        "source_used": "error",
        "citations": [],
        "trace": _append_trace(state, "Stopped early → API ERROR"),
    }


def generate_insufficient(state: AgentState) -> dict[str, Any]:
    answer = (
        "I couldn't find enough reliable evidence in NovaRetail's internal IT knowledge "
        "base or verified public sources to answer your question accurately.\n\n"
        "**Recommended next steps:**\n"
        "- Try rephrasing with the specific app, error message, or device (Windows/macOS).\n"
        "- Submit a ticket at `https://support.novaretail.internal` or email `it-support@novaretail.com`.\n"
        "- For urgent outages, call the 24/7 Service Desk Hotline at extension `4111` (`+1-800-555-0199`)."
    )
    return {
        "answer": answer,
        "source_used": "insufficient_evidence",
        "citations": [],
        "trace": _append_trace(
            state, "Max retries reached → INSUFFICIENT EVIDENCE"
        ),
    }


# ---------------------------------------------------------------------------
# Conditional edges
# ---------------------------------------------------------------------------


def _decide_after_route(state: AgentState) -> str:
    if state.get("fatal_error"):
        return "error"
    return "direct" if state.get("route") == "direct" else "kb"


def _decide_after_retrieve(state: AgentState) -> str:
    return "error" if state.get("fatal_error") else "grade"


def _decide_after_kb_grade(state: AgentState) -> str:
    if state.get("fatal_error"):
        return "error"
    return "good" if state.get("kb_grade") == "good" else "weak"


def _decide_after_web_grade(state: AgentState) -> str:
    if state.get("fatal_error"):
        return "error"
    if state.get("web_grade") == "good":
        return "good"
    max_retries = get_settings().max_retries
    if state.get("retries", 0) < max_retries:
        return "retry"
    return "insufficient"


def _decide_after_rewrite(state: AgentState) -> str:
    if state.get("fatal_error"):
        return "error"
    if state.get("rewrite_changed", True):
        return "retrieve"
    return "insufficient"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------


@lru_cache
def build_workflow():
    graph = StateGraph(AgentState)

    graph.add_node("route_question", route_question)
    graph.add_node("generate_direct", generate_direct)
    graph.add_node("retrieve_kb", retrieve_private_kb)
    graph.add_node("grade_kb", grade_kb_evidence)
    graph.add_node("generate_from_kb", generate_from_kb)
    graph.add_node("web_search", web_search)
    graph.add_node("grade_web", grade_web_evidence)
    graph.add_node("generate_from_web", generate_from_web)
    graph.add_node("rewrite_query", rewrite_query)
    graph.add_node("generate_insufficient", generate_insufficient)
    graph.add_node("generate_error", generate_error)

    graph.add_edge(START, "route_question")
    graph.add_conditional_edges(
        "route_question",
        _decide_after_route,
        {"direct": "generate_direct", "kb": "retrieve_kb", "error": "generate_error"},
    )
    graph.add_edge("generate_direct", END)

    graph.add_conditional_edges(
        "retrieve_kb",
        _decide_after_retrieve,
        {"grade": "grade_kb", "error": "generate_error"},
    )
    graph.add_conditional_edges(
        "grade_kb",
        _decide_after_kb_grade,
        {"good": "generate_from_kb", "weak": "web_search", "error": "generate_error"},
    )
    graph.add_edge("generate_from_kb", END)

    graph.add_edge("web_search", "grade_web")
    graph.add_conditional_edges(
        "grade_web",
        _decide_after_web_grade,
        {
            "good": "generate_from_web",
            "retry": "rewrite_query",
            "insufficient": "generate_insufficient",
            "error": "generate_error",
        },
    )
    graph.add_conditional_edges(
        "rewrite_query",
        _decide_after_rewrite,
        {
            "retrieve": "retrieve_kb",
            "insufficient": "generate_insufficient",
            "error": "generate_error",
        },
    )
    graph.add_edge("generate_from_web", END)
    graph.add_edge("generate_insufficient", END)
    graph.add_edge("generate_error", END)

    return graph.compile()


def run_agentic_rag(question: str) -> dict[str, Any]:
    """Execute the full Agentic RAG workflow and return a clean API payload."""
    app = build_workflow()
    result = app.invoke({"question": question, "retries": 0, "trace": []})
    return {
        "answer": result.get("answer", ""),
        "source_used": result.get("source_used", "insufficient_evidence"),
        "trace": result.get("trace", []),
        "citations": result.get("citations", []),
        "retries": result.get("retries", 0),
    }
