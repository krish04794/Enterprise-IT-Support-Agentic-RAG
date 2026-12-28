import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.audit import AuditLogger
from app.services.ingestion import (
    chunk_documents,
    load_and_chunk_file,
    sanitize_filename,
    validate_file_extension,
)


class TestIngestion(unittest.TestCase):
    def test_validate_supported_extensions(self) -> None:
        self.assertEqual(validate_file_extension("handbook.PDF"), ".pdf")
        self.assertEqual(validate_file_extension("notes.txt"), ".txt")
        self.assertEqual(validate_file_extension("runbook.md"), ".md")
        self.assertEqual(validate_file_extension("policy.docx"), ".docx")

    def test_validate_unsupported_extension_raises(self) -> None:
        with self.assertRaises(ValueError):
            validate_file_extension("malware.exe")
        with self.assertRaises(ValueError):
            validate_file_extension("noext")

    def test_sanitize_filename_strips_traversal(self) -> None:
        self.assertEqual(sanitize_filename("../../evil file!.md"), "evil_file_.md")

    def test_load_and_chunk_sample_kb(self) -> None:
        sample_dir = Path(get_settings().sample_kb_dir)
        handbook = sample_dir / "company_it_handbook.md"
        self.assertTrue(handbook.exists(), f"Missing {handbook}")

        chunks = load_and_chunk_file(handbook, chunk_size=500, chunk_overlap=50)
        self.assertGreater(len(chunks), 2)
        self.assertEqual(chunks[0].metadata["filename"], "company_it_handbook.md")
        self.assertEqual(chunks[0].metadata["chunk_index"], 0)

    def test_load_and_chunk_txt_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "guide.txt"
            txt_path.write_text("VPN setup step one. " * 60, encoding="utf-8")
            chunks = load_and_chunk_file(txt_path, chunk_size=250, chunk_overlap=40)
            self.assertGreater(len(chunks), 1)
            self.assertIn("VPN setup", chunks[0].page_content)

    def test_chunk_empty_documents(self) -> None:
        self.assertEqual(chunk_documents([]), [])


class TestAuditAndApi(unittest.TestCase):
    def test_audit_logger_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_audit.db"
            audit = AuditLogger(db_path=str(db_path))
            row_id = audit.log_query(
                question="How do I connect to VPN?",
                answer="Open GlobalProtect.",
                source_used="private_kb",
                trace=["Router → KB", "KB evidence grade → GOOD"],
                citations=[{"type": "private_kb", "title": "company_it_handbook.md"}],
                retries=0,
            )
            self.assertGreater(row_id, 0)
            rows = audit.recent_queries(limit=5)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source_used"], "private_kb")

    def test_ingest_rejects_bad_admin_key(self) -> None:
        client = TestClient(app)
        resp = client.post(
            "/api/ingest",
            headers={"X-Admin-Key": "wrong-key"},
            files={"file": ("test.txt", b"hello world", "text/plain")},
        )
        self.assertEqual(resp.status_code, 401)

    def test_home_page_renders(self) -> None:
        client = TestClient(app)
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("NovaRetail", resp.text)


if __name__ == "__main__":
    unittest.main()
