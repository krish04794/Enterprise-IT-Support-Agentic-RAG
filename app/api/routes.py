import secrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Header, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.vectorstore import check_vectorstore_status
from app.rag.workflow import run_agentic_rag
from app.services.audit import get_audit_logger
from app.services.ingestion import (
    ingest_file,
    sanitize_filename,
    validate_file_extension,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["Enterprise IT Support RAG"])


class ChatRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Employee IT support question.",
    )


class Citation(BaseModel):
    type: str
    title: str
    url: str = ""
    snippet: str = ""


class ChatResponse(BaseModel):
    answer: str
    source_used: str
    trace: list[str]
    citations: list[Citation] = Field(default_factory=list)
    retries: int = 0


class IngestResponse(BaseModel):
    status: str
    filename: str
    chunks_indexed: int
    namespace: str


def _verify_admin_key(x_admin_key: str | None) -> None:
    expected = get_settings().admin_api_key
    if not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Key header.",
        )


@router.get("/health")
def health_check() -> dict[str, Any]:
    settings = get_settings()
    active_model = settings.groq_model if settings.groq_api_key else settings.openai_model
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "provider": "groq" if settings.groq_api_key else "openai",
        "model": active_model,
        "embedding_model": settings.embedding_model,
        "keys_configured": {
            "groq": bool(settings.groq_api_key),
            "openai": bool(settings.openai_api_key),
            "tavily": bool(settings.tavily_api_key),
            "pinecone": bool(settings.pinecone_api_key),
        },
        "vectorstore": check_vectorstore_status(),
    }


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    question = payload.question.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question must not be empty.",
        )

    try:
        result = run_agentic_rag(question)
    except Exception as exc:
        logger.exception("Chat workflow failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Workflow execution failed: {exc}",
        ) from exc

    try:
        get_audit_logger().log_query(
            question=question,
            answer=result["answer"],
            source_used=result["source_used"],
            trace=result["trace"],
            citations=result["citations"],
            retries=result["retries"],
        )
    except Exception as exc:
        logger.warning("Failed to record query audit log: %s", exc)

    return ChatResponse(**result)


@router.post("/ingest", response_model=IngestResponse)
async def ingest_document(
    file: UploadFile = File(...),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> IngestResponse:
    _verify_admin_key(x_admin_key)

    original_name = file.filename or ""
    try:
        validate_file_extension(original_name)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    safe_name = sanitize_filename(original_name)
    dest_path = upload_dir / safe_name

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    dest_path.write_bytes(content)

    try:
        chunk_count = ingest_file(dest_path)
    except Exception as exc:
        logger.exception("Ingestion failed for %s: %s", safe_name, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document ingestion failed: {exc}",
        ) from exc

    try:
        get_audit_logger().log_ingestion(
            filename=safe_name,
            chunks_indexed=chunk_count,
            namespace=settings.pinecone_namespace,
        )
    except Exception as exc:
        logger.warning("Failed to record ingestion audit log: %s", exc)

    return IngestResponse(
        status="success",
        filename=safe_name,
        chunks_indexed=chunk_count,
        namespace=settings.pinecone_namespace,
    )


@router.get("/audit")
def get_audit(
    limit: int = 20,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> dict[str, Any]:
    _verify_admin_key(x_admin_key)
    return {"items": get_audit_logger().recent_queries(limit=limit)}
