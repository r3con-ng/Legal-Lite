import os
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from conftest import API, PASSWORD, data, register, review, upload
from fastapi.testclient import TestClient
from sqlalchemy import text
from vercel.blob import sync as blob

from backend.app import runtime
from backend.app.config import Settings
from backend.app.db import Document, LegalChunk, PendingBlobDeletion, User, utcnow
from backend.app.main import create_app
from backend.app.runtime import Runtime
from backend.app.sources import build_embeddings, has_vectors, retrieve_legal


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Requires a disposable migrated PostgreSQL/pgvector database")
def test_postgres_migration_vector_search_and_workflow(tmp_path, monkeypatch):
    dsn = os.environ["TEST_POSTGRES_URL"]
    monkeypatch.setenv("DATABASE_URL", dsn)
    command.upgrade(Config("alembic.ini"), "head")
    origin = "https://workspace.example.com"
    app = create_app(Settings(app_env="production", secure_cookies=True, frontend_origin=origin, database_url=dsn,
                              upload_dir=tmp_path / "private", ollama_enabled=False))

    class FakeEmbeddings:
        embedding_name = "test-public-fixtures"

        def embed(self, inputs, **_):
            return [[1 if d == index else 0 for d in range(1024)] for index, _ in enumerate(inputs)]

    with TestClient(app, base_url=origin) as client:
        rt = app.state.runtime
        assert rt.engine.dialect.name == "postgresql"
        with rt.db.begin() as db:
            assert db.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
            assert build_embeddings(db, FakeEmbeddings()) >= 5
            first = [float(x) for x in db.get(LegalChunk, "in-tpa-1882-s105").embedding]
            assert has_vectors(db, FakeEmbeddings.embedding_name)
            ranked = retrieve_legal(db, "semantic search only", vector=first, embedding_model=FakeEmbeddings.embedding_name)
            assert [(hit.source.source_id, hit.method) for hit in ranked] == [("in-tpa-1882-s105", "vector")]
            assert not retrieve_legal(db, "semantic search only", vector=first, jurisdiction="XX", embedding_model=FakeEmbeddings.embedding_name)
        response = client.post(f"{API}/auth/register", headers={"Origin": origin},
                               json={"email": f"test-{uuid4().hex[:8]}@example.com", "password": PASSWORD})
        data(response, 201)
        assert all(flag in response.headers["set-cookie"] for flag in ("Secure", "HttpOnly", "SameSite=lax"))
        assert client.get("/docs").status_code == client.get("/openapi.json").status_code == 404
        doc = upload(client)["document_id"]
        path, analysis = review(client, doc)
        assert analysis["status"] == "completed" and len(data(client.get(f"{path}/clauses"))) >= 10
        question = {"message": "When is my deposit returned?"}
        chat = data(client.post(f"{API}/documents/{doc}/chat", json=question))
        assert chat["citations"] and client.delete(f"{API}/documents/{doc}").status_code == 204


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Requires a disposable PostgreSQL/pgvector database")
def test_hosted_startup_preserves_active_jobs_and_requests_recover_stale_jobs(monkeypatch):
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "synthetic-only")
    origin = "https://preview.example.com"
    settings = Settings(vercel_env="preview", vercel_url="preview.example.com", database_url=os.environ["TEST_POSTGRES_URL"])
    seed = Runtime(settings)
    seed.initialize()
    active, stale = str(uuid4()), str(uuid4())
    app = create_app(settings)
    account = None
    try:
        with TestClient(app, base_url=origin) as client:
            assert data(client.get(f"{API}/capabilities"))["max_upload_mb"] == 4
            account = register(client, f"hosted-{uuid4().hex[:8]}@example.com")["user_id"]
            for identifier, age in ((active, 0), (stale, 10)):
                with seed.db.begin() as db:
                    db.add(Document(id=identifier, owner_id=account, filename="Synthetic.pdf", kind="pdf",
                                    mime_type="application/pdf", status="processing", size_bytes=1,
                                    created_at=utcnow() - timedelta(minutes=age)))

            second = create_app(settings)
            with TestClient(second, base_url=origin) as other:
                other.cookies.update(client.cookies)
                assert data(other.get(f"{API}/documents/{active}"))["status"] == "processing"
                failed = data(other.get(f"{API}/documents/{stale}"))
                assert (failed["status"], failed["error_code"]) == ("failed", "JOB_INTERRUPTED")
    finally:
        if account is not None:
            with seed.db.begin() as db:
                db.delete(db.get(User, account))
        seed.engine.dispose()


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Requires a disposable PostgreSQL/pgvector database")
def test_hosted_document_deletion_cleans_up_a_late_report_write(monkeypatch):
    objects, late_writes = {}, {}

    def put(path, content, *, access, **_):
        assert access == "private"
        if path.endswith(".pdf"):
            late_writes[path] = content
            raise TimeoutError("Synthetic timeout before the Blob write finishes")
        objects[path] = content

    def get(path, *, access):
        assert access == "private"
        return SimpleNamespace(body=objects[path])

    def delete(paths):
        for path in [paths] if isinstance(paths, str) else paths:
            objects.pop(path, None)

    def query(*, prefix):
        return [SimpleNamespace(pathname=path) for path in objects if path.startswith(prefix)]

    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "synthetic-only")
    monkeypatch.setattr(blob, "put_blob", put)
    monkeypatch.setattr(blob, "get_blob", get)
    monkeypatch.setattr(blob, "delete_blob", delete)
    monkeypatch.setattr(blob, "query_blobs", query)
    origin = "https://preview.example.com"
    settings = Settings(vercel_env="preview", vercel_url="preview.example.com", database_url=os.environ["TEST_POSTGRES_URL"])
    app, other = create_app(settings), create_app(settings)
    with TestClient(app, base_url=origin) as client, TestClient(other, base_url=origin) as second:
        rt = app.state.runtime
        account = register(client, f"report-{uuid4().hex[:8]}@example.com")["user_id"]
        try:
            second.cookies.update(client.cookies)
            identifier = upload(client)["document_id"]
            document = f"{API}/documents/{identifier}"
            analysis, _ = review(client, identifier)
            failed_id = data(client.post(f"{analysis}/reports"), 202)["report_id"]
            assert data(second.get(f"{API}/reports/{failed_id}"))["status"] == "failed"

            def delete_during_render(*_):
                assert second.delete(document).status_code == 204
                return b"Synthetic PDF"

            monkeypatch.setattr(runtime, "create_pdf", delete_during_render)
            concurrent_id = data(client.post(f"{analysis}/reports"), 202)["report_id"]
            assert second.get(f"{API}/reports/{concurrent_id}").status_code == 404
            assert not objects
            failed_path = rt.storage.report(identifier, failed_id)
            assert set(late_writes) == {failed_path}
            objects.update(late_writes)
            with rt.db.begin() as db:
                for key in (failed_id, concurrent_id):
                    pending = db.get(PendingBlobDeletion, rt.storage.report(identifier, key))
                    assert pending is not None
                    pending.retry_at = utcnow() - timedelta(seconds=1)
            other.state.runtime.maintenance()
            assert not objects
        finally:
            with rt.db.begin() as db:
                db.delete(db.get(User, account))
