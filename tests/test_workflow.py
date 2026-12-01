from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pymupdf
from conftest import API, PASSWORD, SAMPLE, data, expect_error, register, review, upload
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from vercel.blob import sync as blob

from backend.app.auth import COOKIE
from backend.app.db import (
    Analysis,
    AuthSession,
    ChatMessage,
    ChatSession,
    Clause,
    Document,
    DocumentPage,
    Observation,
    PendingBlobDeletion,
    Report,
    User,
    utcnow,
)
from backend.app.extraction import DOCX


def test_complete_workflow_ownership_report_and_deletion(client, app, settings, caplog):
    caplog.set_level("INFO", logger="legal_lite")
    text = "Synthetic rental agreement.pdf"
    owner = register(client)
    item = upload(client, filename=f"../{text}")
    assert item["filename"] == text and item["status"] == "uploaded"
    identifier = item["document_id"]
    doc = f"{API}/documents/{identifier}"
    assert data(client.get(f"{API}/documents"))["items"][0]["document_id"] == identifier
    pages = data(client.get(f"{doc}/pages"))
    assert [p["page_number"] for p in pages] == [1, 2, 3]
    assert all(p["extraction_method"] == "native_pdf" for p in pages)
    png = client.get(f"{doc}/pages/1/preview")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG") and png.headers["cache-control"] == "no-store"
    path, analysis = review(client, identifier)
    assert analysis["status"] == "completed" and analysis["model_provider"] == "fallback"
    assert set(analysis["summary"]) == {"en", "hi"} and analysis["used_fallback"]
    clauses = data(client.get(f"{path}/clauses"))
    mapping = {clause["clause_id"]: clause for clause in clauses}
    source = "\n\n".join(p["text"] for p in pages)
    for clause in clauses:
        assert source[clause["offset_start"]:clause["offset_end"]] == clause["original_text"]
    deposit = next(clause for clause in clauses if clause["category"] == "deposit")
    assert "INR 24,000" in deposit["explanations"]["en"]["plain_language"]
    assert "INR 24,000 की सुरक्षा राशि" in deposit["explanations"]["hi"]["plain_language"]
    flags = data(client.get(f"{path}/observations"))
    assert flags == analysis["observations"] and len(flags) == 6
    for flag in flags:
        assert flag["supporting_excerpt"] in mapping[flag["clause_id"]]["original_text"]
        for source_id in flag["legal_source_ids"]:
            assert data(client.get(f"{API}/legal-sources/{source_id}"))["source_id"] == source_id
    question = "When is my deposit returned?"
    answer = data(client.post(f"{doc}/chat", json={"message": question}))
    assert "does not give a refund deadline" in answer["answer"] and answer["insufficient_evidence"]
    assert answer["citations"][0]["clause_id"] == deposit["clause_id"] and answer["citations"][0]["page_number"] == 1
    history = f"{doc}/chat/{answer['session_id']}"
    assert [entry["role"] for entry in data(client.get(history))["messages"]] == ["user", "assistant"]
    assert data(client.get(f"{doc}/chat"))[0]["session_id"] == answer["session_id"]
    legal = data(client.post(f"{doc}/chat", json={"message": "What does the law say about the notice period for termination?"}))
    assert any(c["source_id"] == "in-tpa-1882-s106" for c in legal["citations"])
    assert legal["insufficient_evidence"]
    unrelated = data(client.post(f"{doc}/chat", json={"message": "What is the temperature on Mars?"}))
    assert unrelated["insufficient_evidence"] and not unrelated["citations"]
    unanswered = data(client.post(f"{doc}/chat", json={"message": "Can I pay my rent in cryptocurrency?"}))
    assert unanswered["insufficient_evidence"] and unanswered["citations"]
    assert "may not answer the question" in unanswered["answer"]

    report = data(client.post(f"{path}/reports"), 202)
    report_path = f"{API}/reports/{report['report_id']}"
    assert data(client.get(report_path))["status"] == "completed"
    generated = client.get(f"{report_path}/download")
    assert generated.status_code == 200 and generated.headers["content-disposition"].startswith("attachment")
    with pymupdf.open(stream=generated.content, filetype="pdf") as pdf:
        extracted = " ".join(" ".join(page.get_text().split()) for page in pdf)
        assert "INR 24,000" in extracted and "Not legal advice" in extracted
        assert "in-tpa-1882-s106" in extracted and any("NotoSansDevanagari" in str(page.get_fonts()) for page in pdf)
        assert any("web.archive.org" in link.get("uri", "") for page in pdf for link in page.get_links())
    assert any((settings.upload_dir / identifier).glob("*.pdf"))

    scoped = [doc, f"{doc}/pages", f"{doc}/pages/1/preview", f"{doc}/chat", history,
              path, f"{path}/clauses", f"{path}/observations", report_path, f"{report_path}/download"]
    # Separate transport without starting a second application lifespan.
    outsider = TestClient(app)
    for endpoint in scoped:
        expect_error(outsider.get(endpoint), 401, "AUTH_REQUIRED")
    expect_error(outsider.post(f"{doc}/analyze", json={}), 401, "AUTH_REQUIRED")
    intruder = register(outsider, "other-renter@example.com")
    assert intruder["user_id"] != owner["user_id"]
    for endpoint in scoped:
        expect_error(outsider.get(endpoint), 404, "NOT_FOUND")
    expect_error(outsider.delete(doc), 404, "NOT_FOUND")
    expect_error(outsider.post(f"{path}/reports"), 404, "NOT_FOUND")
    expect_error(outsider.post(f"{doc}/chat", json={"message": question}), 404, "NOT_FOUND")
    their_doc = upload(outsider)["document_id"]
    expect_error(outsider.post(f"{API}/documents/{their_doc}/chat", json={"message": question, "session_id": answer["session_id"]}), 404, "NOT_FOUND")
    outsider.delete(f"{API}/documents/{their_doc}")
    outsider.close()

    assert client.delete(doc).status_code == 204
    for endpoint in scoped:
        expect_error(client.get(endpoint), 404, "NOT_FOUND")
    assert not (settings.upload_dir / identifier).exists()
    with app.state.runtime.db() as session:
        for table in [Document, DocumentPage, Clause, Observation, Analysis, ChatSession, ChatMessage, Report]:
            assert session.scalar(select(func.count()).select_from(table)) == 0
    for secret in [text, "INR 24,000", question, PASSWORD, "renter@example.com"]:
        assert secret not in caplog.text


def test_authentication_csrf_and_revocation(client, app):
    expect_error(client.get(f"{API}/auth/me"), 401, "AUTH_REQUIRED")
    values = {"email": "Rent@example.com", "password": PASSWORD}
    expect_error(client.post(f"{API}/auth/register", json=values, headers={"Origin": "https://other.example.com"}), 403, "ORIGIN_NOT_ALLOWED")
    response = client.post(f"{API}/auth/register", json=values, headers={"Origin": "http://localhost:3000"})
    owner = data(response, 201)
    assert owner["email"] == "rent@example.com"
    assert "HttpOnly" in response.headers["set-cookie"] and "SameSite=lax" in response.headers["set-cookie"]
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    raw = client.cookies[COOKIE]
    with app.state.runtime.db() as db:
        assert db.get(AuthSession, raw) is None
        assert db.get(User, owner["user_id"]).password_hash.startswith("$argon2id$")
    assert client.post(f"{API}/auth/logout").status_code == 204
    expect_error(client.get(f"{API}/auth/me", headers={"Cookie": f"{COOKIE}={raw}"}), 401, "AUTH_REQUIRED")
    expect_error(client.post(f"{API}/auth/login", json={**values, "password": "not-the-correct-password"}), 401, "INVALID_CREDENTIALS")
    assert data(client.post(f"{API}/auth/login", json=values))["user_id"] == owner["user_id"]
    assert data(client.get(f"{API}/auth/me"))["user_id"] == owner["user_id"]


def test_upload_validation_query_and_docx(client):
    register(client)
    path = f"{API}/documents/upload"
    expect_error(client.post(path, files={"file": ("not.pdf", b"not a PDF", "application/pdf")}), 415, "UNSUPPORTED_FILE")
    expect_error(client.post(path, files={"file": ("not.pdf", SAMPLE.read_bytes(), "text/plain")}), 415, "UNSUPPORTED_FILE")
    expect_error(client.post(path, files={"file": ("empty.pdf", b"", "application/pdf")}), 422, "EMPTY_FILE")
    expect_error(client.post(path, files={"file": ("large.pdf", b"%PDF-" + b"a" * 1_200_000, "application/pdf")}), 413, "FILE_TOO_LARGE")
    expect_error(client.post(path, files={"file": ("oversize.pdf", b"%PDF-" + b"a" * 1_050_000, "application/pdf")}), 413, "FILE_TOO_LARGE")
    expect_error(client.post(path, files={"file": ("fake.pdf", b"%PDF-1.7\ninvalid", "application/pdf")}), 422, "INVALID_PDF")
    with pymupdf.open() as pdf:
        for _ in range(6):
            pdf.new_page()
        expect_error(client.post(path, files={"file": ("many.pdf", pdf.tobytes(), "application/pdf")}), 413, "PAGE_LIMIT_EXCEEDED")
        pdf.delete_pages(1, 5)
        encrypted = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="synthetic", owner_pw="synthetic-owner")
    expect_error(client.post(path, files={"file": ("encrypted.pdf", encrypted, "application/pdf")}), 422, "ENCRYPTED_PDF")
    with pymupdf.open() as pdf:
        pdf.new_page()
        empty = pdf.tobytes()
    # Retry in another owner bucket since expensive operations are rate limited.
    register(client, "second@example.com")
    blank = upload(client, empty)["document_id"]
    blank_doc = data(client.get(f"{API}/documents/{blank}"))
    assert blank_doc["status"] == "failed" and blank_doc["error_code"] == "NO_READABLE_TEXT"
    expect_error(client.post(f"{API}/documents/{blank}/analyze", json={}), 409, "DOCUMENT_NOT_READY")
    word = upload(client, SAMPLE.with_suffix(".docx").read_bytes(), "Synthetic.docx", DOCX)
    pages = data(client.get(f"{API}/documents/{word['document_id']}/pages"))
    assert [page["page_number"] for page in pages] == [1, 2, 3]
    assert all(page["extraction_method"] == "docx" for page in pages)
    assert "Renewal" in data(client.get(f"{API}/documents/{word['document_id']}/pages?page=2"))[0]["text"]
    expect_error(client.get(f"{API}/documents/{word['document_id']}/pages?page=9"), 404, "NOT_FOUND")
    expect_error(client.get(f"{API}/documents/not-a-uuid"), 422, "VALIDATION_ERROR")
    expect_error(client.get(f"{API}/documents/{uuid4()}"), 404, "NOT_FOUND")
    listed = data(client.get(f"{API}/documents?limit=1"))
    assert listed["items"][0]["document_id"] == word["document_id"]
    second = data(client.get(f"{API}/documents?limit=1&cursor={listed['next_cursor']}"))
    assert second["items"][0]["document_id"] == blank and second["next_cursor"] is None


def test_report_expiry_and_cleanup(client, app):
    register(client)
    doc = upload(client)["document_id"]
    path, _ = review(client, doc)
    key = data(client.post(f"{path}/reports"), 202)["report_id"]
    rt = app.state.runtime
    with rt.db.begin() as db:
        db.get(Report, key).expires_at = utcnow() - timedelta(seconds=1)
    expect_error(client.get(f"{API}/reports/{key}/download"), 404, "NOT_FOUND")
    rt.maintenance()
    assert not rt.storage.report(doc, key).exists()
    assert data(client.post(f"{path}/reports"), 202)["report_id"] != key


def test_private_blob_deletion_survives_provider_failure(app, monkeypatch):
    objects = {}
    unavailable = True

    def put(path, content, *, access, **_):
        assert access == "private"
        objects[path] = content

    def read(path, *, access):
        assert access == "private"
        return SimpleNamespace(body=objects[path])

    def delete(paths):
        if unavailable:
            raise OSError("Synthetic provider outage")
        for path in [paths] if isinstance(paths, str) else paths:
            objects.pop(path, None)

    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "synthetic-only")
    monkeypatch.setattr(blob, "put_blob", put)
    monkeypatch.setattr(blob, "get_blob", read)
    monkeypatch.setattr(blob, "delete_blob", delete)
    monkeypatch.setattr(blob, "query_blobs", lambda *, prefix: [
        SimpleNamespace(pathname=path) for path in objects if path.startswith(prefix)
    ])

    with TestClient(app) as client:
        register(client)
        identifier = upload(client)["document_id"]
        analysis_path, _ = review(client, identifier)
        key = data(client.post(f"{analysis_path}/reports"), 202)["report_id"]
        assert len(objects) == 2
        rt = app.state.runtime
        with rt.db.begin() as db:
            db.get(Report, key).expires_at = utcnow() - timedelta(seconds=1)
        rt.maintenance()
        expect_error(client.get(f"{API}/reports/{key}/download"), 404, "NOT_FOUND")
        assert client.delete(f"{API}/documents/{identifier}").status_code == 204
        expect_error(client.get(f"{API}/documents/{identifier}"), 404, "NOT_FOUND")
        assert len(objects) == 2
        with rt.db.begin() as db:
            pending = db.scalars(select(PendingBlobDeletion)).all()
            assert {item.path for item in pending} == {
                f"documents/{identifier}/", rt.storage.report(identifier, key),
            }
            for item in pending:
                item.retry_at = utcnow() - timedelta(seconds=1)

    unavailable = False
    with TestClient(app):
        assert not objects
        with app.state.runtime.db() as db:
            assert not db.scalars(select(PendingBlobDeletion)).all()
