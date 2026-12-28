from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.services.ingestion import ingest_directory


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    logger = get_logger(__name__)

    sample_dir = Path(settings.sample_kb_dir)
    if not sample_dir.exists():
        logger.error("Sample KB directory not found: %s", sample_dir)
        raise SystemExit(1)

    logger.info(
        "Loading sample KB from '%s' into Pinecone index='%s' namespace='%s'...",
        sample_dir,
        settings.pinecone_index_name,
        settings.pinecone_namespace,
    )
    summary = ingest_directory(sample_dir)

    if not summary:
        logger.warning("No supported files found in %s", sample_dir)
        return

    total = sum(summary.values())
    print("\nSample KB ingestion complete:")
    for filename, count in summary.items():
        print(f"  - {filename}: {count} chunks")
    print(f"Total chunks indexed: {total}")


if __name__ == "__main__":
    main()
