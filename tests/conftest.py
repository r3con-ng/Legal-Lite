from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app

API = "/api/v1"
PASSWORD = "synthetic-only-password"
SAMPLE = Path(__file__).resolve().parents[1] / "sample_docs" / "rental-agreement.pdf"


@pytest.fixture
def settings(tmp_path):
    return Settings(app_env="test", database_url=f"sqlite:///{tmp_path / 'test.db'}", upload_dir=tmp_path / "private",
                    max_upload_mb=1, max_document_pages=5, ollama_enabled=False, ocr_provider="off")


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


def data(response, status=200):
    assert response.status_code == status, response.text
    value = response.json()
    assert value["meta"]["request_id"] == response.headers["x-request-id"]
    assert value["meta"]["api_version"] == "v1"
    assert response.headers["cache-control"] == "no-store"
    return value["data"]


def expect_error(response, status, code):
    assert response.status_code == status, response.text
    value = response.json()
    assert value["error"]["code"] == code
    assert value["meta"]["request_id"] == response.headers["x-request-id"]
    return value["error"]


def register(client, email="renter@example.com"):
    return data(client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD}), 201)


def upload(client, content=None, filename="Synthetic rental agreement.pdf", mime="application/pdf"):
    return data(client.post(f"{API}/documents/upload",
                files={"file": (filename, SAMPLE.read_bytes() if content is None else content, mime)}), 202)


def review(client, doc_id, options=None):
    path = f"{API}/documents/{doc_id}"
    assert data(client.get(path))["status"] == "ready"
    job = data(client.post(f"{path}/analyze", json=options or {}), 202)
    assert job["status"] == "queued"
    path = f"{API}/analyses/{job['analysis_id']}"
    return path, data(client.get(path))
