from functools import lru_cache
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone, ServerlessSpec

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Standard dimensions for supported embedding models
EMBEDDING_DIMENSIONS: dict[str, int] = {
    "sentence-transformers/all-MiniLM-L6-v2": 384,
    "BAAI/bge-small-en-v1.5": 384,
    "BAAI/bge-base-en-v1.5": 768,
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
    "text-embedding-ada-002": 1536,
}


class LocalFastEmbedEmbeddings(Embeddings):
    """Lightweight local ONNX embeddings (no PyTorch or paid API required)."""

    def __init__(self, model_name: str) -> None:
        from fastembed import TextEmbedding

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vec.tolist() for vec in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        vec = next(self._model.embed([text]))
        return vec.tolist()


def get_embedding_dimension() -> int:
    model_name = get_settings().embedding_model
    return EMBEDDING_DIMENSIONS.get(model_name, 384)


@lru_cache
def get_embeddings() -> Embeddings:
    settings = get_settings()
    model_name = settings.embedding_model

    # Use OpenAI embeddings only if an OpenAI embedding model is explicitly requested
    if model_name.startswith("text-embedding-"):
        if not settings.openai_api_key:
            raise RuntimeError(
                f"OPENAI_API_KEY is required for embedding model '{model_name}'."
            )
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=model_name,
            openai_api_key=settings.openai_api_key,
            max_retries=0,
            request_timeout=15,
        )

    logger.info("Loading local embedding model '%s' (fastembed ONNX)...", model_name)
    return LocalFastEmbedEmbeddings(model_name=model_name)


@lru_cache
def get_pinecone_client() -> Pinecone:
    settings = get_settings()
    if not settings.pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is not configured in .env")
    return Pinecone(api_key=settings.pinecone_api_key)


def ensure_index_exists(pc: Pinecone | None = None) -> str:
    """Ensure the configured Pinecone serverless index exists with matching dimension."""
    settings = get_settings()
    client = pc or get_pinecone_client()
    index_name = settings.pinecone_index_name
    target_dim = get_embedding_dimension()

    existing = {idx.name: idx for idx in client.list_indexes()}
    if index_name in existing:
        current_dim = existing[index_name].dimension
        if current_dim != target_dim:
            stats = client.Index(index_name).describe_index_stats()
            vector_count = stats.get("total_vector_count", 0)
            if vector_count == 0:
                logger.warning(
                    "Recreating empty Pinecone index '%s' (%s -> %s dims) to match '%s'...",
                    index_name,
                    current_dim,
                    target_dim,
                    settings.embedding_model,
                )
                client.delete_index(index_name)
            else:
                raise RuntimeError(
                    f"Pinecone index '{index_name}' has dimension {current_dim} "
                    f"(with {vector_count} vectors), but '{settings.embedding_model}' "
                    f"outputs {target_dim} dims. Choose a new PINECONE_INDEX_NAME in .env "
                    f"or match EMBEDDING_MODEL."
                )
        else:
            return index_name

    logger.info(
        "Creating Pinecone index '%s' (dim=%s, metric=cosine)...",
        index_name,
        target_dim,
    )
    client.create_index(
        name=index_name,
        dimension=target_dim,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )
    return index_name


def get_vectorstore() -> PineconeVectorStore:
    """Return a PineconeVectorStore bound to the configured index and namespace."""
    settings = get_settings()
    pc = get_pinecone_client()
    index_name = ensure_index_exists(pc)
    index = pc.Index(index_name)

    return PineconeVectorStore(
        index=index,
        embedding=get_embeddings(),
        namespace=settings.pinecone_namespace,
    )


def retrieve_kb(query: str, k: int | None = None) -> list[Document]:
    """Query the private Pinecone knowledge base."""
    settings = get_settings()
    top_k = k or settings.top_k
    vectorstore = get_vectorstore()
    docs = vectorstore.similarity_search(query, k=top_k)
    logger.info(
        "Retrieved %s chunks from Pinecone index='%s' namespace='%s'",
        len(docs),
        settings.pinecone_index_name,
        settings.pinecone_namespace,
    )
    return docs


def index_documents(documents: list[Document]) -> int:
    """Embed and upsert document chunks into the configured Pinecone namespace."""
    if not documents:
        return 0
    settings = get_settings()
    vectorstore = get_vectorstore()
    vectorstore.add_documents(documents)
    logger.info(
        "Indexed %s chunks into Pinecone index='%s' namespace='%s'",
        len(documents),
        settings.pinecone_index_name,
        settings.pinecone_namespace,
    )
    return len(documents)


def check_vectorstore_status() -> dict[str, Any]:
    """Non-mutating status check for the /api/health endpoint."""
    settings = get_settings()
    if not settings.pinecone_api_key:
        return {"configured": False, "status": "missing_api_key"}
    try:
        pc = get_pinecone_client()
        existing = {idx.name: idx for idx in pc.list_indexes()}
        exists = settings.pinecone_index_name in existing
        vector_count: int | None = None
        dimension: int | None = None
        if exists:
            dimension = existing[settings.pinecone_index_name].dimension
            stats = pc.Index(settings.pinecone_index_name).describe_index_stats()
            namespaces = stats.get("namespaces") or {}
            ns_stats = namespaces.get(settings.pinecone_namespace) or {}
            vector_count = ns_stats.get("vector_count", 0)
        return {
            "configured": True,
            "index_name": settings.pinecone_index_name,
            "namespace": settings.pinecone_namespace,
            "index_exists": exists,
            "dimension": dimension,
            "namespace_vector_count": vector_count,
            "status": "ok" if exists else "index_not_created",
        }
    except Exception as exc:
        logger.warning("Pinecone health check failed: %s", exc)
        return {"configured": True, "status": "error", "detail": str(exc)}
