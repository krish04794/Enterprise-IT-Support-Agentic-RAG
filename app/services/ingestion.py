from pathlib import Path
import re

from docx import Document as DocxDocument
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.core.logging import get_logger
from app.rag.vectorstore import index_documents

logger = get_logger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx"}
DEFAULT_CHUNK_SIZE = 900
DEFAULT_CHUNK_OVERLAP = 150


def validate_file_extension(filename: str) -> str:
    """Return the normalized lowercase extension if supported, else raise ValueError."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(
            f"Unsupported file type '{suffix or 'none'}'. Allowed types: {allowed}"
        )
    return suffix


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal and unsafe characters from an uploaded filename."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "document.txt"


def load_document_pages(file_path: str | Path) -> list[Document]:
    """Load text from a .pdf, .txt, .md, or .docx file into LangChain Documents."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    ext = validate_file_extension(path.name)
    docs: list[Document] = []

    if ext in {".txt", ".md"}:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            docs.append(
                Document(
                    page_content=text,
                    metadata={"source": path.name, "filename": path.name},
                )
            )
    elif ext == ".pdf":
        reader = PdfReader(str(path))
        for page_num, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            if text:
                docs.append(
                    Document(
                        page_content=text,
                        metadata={
                            "source": path.name,
                            "filename": path.name,
                            "page": page_num,
                        },
                    )
                )
    elif ext == ".docx":
        word_doc = DocxDocument(str(path))
        paragraphs = [p.text.strip() for p in word_doc.paragraphs if p.text.strip()]
        # Also extract table cell text when present
        for table in word_doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    paragraphs.append(row_text)
        text = "\n\n".join(paragraphs).strip()
        if text:
            docs.append(
                Document(
                    page_content=text,
                    metadata={"source": path.name, "filename": path.name},
                )
            )

    return docs


def chunk_documents(
    documents: list[Document],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Document]:
    """Split documents into overlapping chunks suitable for vector indexing."""
    if not documents:
        return []
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(documents)
    for idx, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = idx
    return chunks


def load_and_chunk_file(
    file_path: str | Path,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Document]:
    """Convenience helper to validate, load, and chunk a single document."""
    docs = load_document_pages(file_path)
    return chunk_documents(docs, chunk_size=chunk_size, chunk_overlap=chunk_overlap)


def ingest_file(
    file_path: str | Path,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> int:
    """Load, chunk, and index a single file into Pinecone. Returns chunk count."""
    chunks = load_and_chunk_file(
        file_path, chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
    if not chunks:
        logger.warning("No extractable text found in %s", file_path)
        return 0
    return index_documents(chunks)


def ingest_directory(directory: str | Path) -> dict[str, int]:
    """Ingest all supported files in a directory. Returns {filename: chunk_count}."""
    dir_path = Path(directory)
    if not dir_path.exists():
        raise FileNotFoundError(f"Directory not found: {dir_path}")

    summary: dict[str, int] = {}
    files = sorted(
        p for p in dir_path.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    for file_path in files:
        logger.info("Ingesting %s ...", file_path.name)
        summary[file_path.name] = ingest_file(file_path)
    return summary
