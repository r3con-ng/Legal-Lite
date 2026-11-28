import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from conftest import API, PASSWORD, data, review, upload
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.config import Settings
from backend.app.db import LegalChunk
from backend.app.main import create_app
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
