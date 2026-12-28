import json
import logging
import re
from pathlib import Path
from types import SimpleNamespace

from conftest import API, data, expect_error, register
from fastapi import Request
from sqlalchemy import event

from backend.app import extraction
from backend.app.auth import throttle
from backend.app.db import Document
from backend.app.main import UPLOAD_PATH
from backend.app.web import IP_HEADER, MESSAGES, APIError, client_ip, error_response


def request_from(peer: str | None, forwarded: str | None = None) -> Request:
    headers = [(IP_HEADER.encode(), forwarded.encode())] if forwarded is not None else []
    scope = {"type": "http", "headers": headers}
    if peer is not None:
        scope["client"] = (peer, 1234)
    return Request(scope)


class RateRecorder:
    def __init__(self):
        self.keys: list[str] = []

    def check(self, action: str, key: str, limit: int, seconds: int = 60) -> None:
        self.keys.append(key)


def test_every_document_error_code_has_a_message():
    codes = document_error_codes()
    assert len(codes) >= 8
    assert codes <= MESSAGES.keys()


def document_error_codes() -> set[str]:
    source = Path(extraction.__file__).read_text(encoding="utf-8")
    return set(re.findall(r'DocumentError\("([A-Z_]+)"\)', source))


JOB_ERROR_CODES = {
    "NO_READABLE_TEXT", "JOB_INTERRUPTED", "EXTRACTION_FAILED", "MODEL_UNAVAILABLE", "ANALYSIS_FAILED",
    "REPORT_FAILED", "INVALID_PDF", "INVALID_DOCX", "PAGE_LIMIT_EXCEEDED", "EXTRACTED_TEXT_LIMIT", "EXTRACTION_TIMEOUT",
}


def test_frontend_has_a_message_for_every_job_error_code():
    root = Path(__file__).resolve().parents[1]
    frontend_source = (root / "frontend/lib/api.ts").read_text(encoding="utf-8")
    block = frontend_source.split("export const jobErrors", 1)[1].split("};", 1)[0]
    frontend = set(re.findall(r"^\s+([A-Z_]+):", block, re.MULTILINE))
    assert JOB_ERROR_CODES <= frontend, sorted(JOB_ERROR_CODES - frontend)

    runtime_source = (root / "backend/app/runtime.py").read_text(encoding="utf-8")
    stored = set(re.findall(r'error_code="([A-Z_]+)"', runtime_source))
    stored |= set(re.findall(r'mark_failed\([^,]+, [^,]+, "([A-Z_]+)"\)', runtime_source))
    assert stored <= JOB_ERROR_CODES, sorted(stored - JOB_ERROR_CODES)


def test_unknown_error_code_normalises_instead_of_raising(caplog):
    caplog.set_level(logging.ERROR, logger="legal_lite")
    exc = APIError("NOT_A_REAL_CODE")
    assert exc.status_code == 500
    assert exc.code == "INTERNAL_ERROR"

    response = error_response(Request({"type": "http", "state": {"request_id": "test-request"}}), "NOT_A_REAL_CODE")
    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["message"] == MESSAGES["INTERNAL_ERROR"][1]
    assert "NOT_A_REAL_CODE" in caplog.text


def test_upload_cap_path_matches_registered_route(app):
    assert "post" in app.openapi()["paths"][UPLOAD_PATH]


def test_oversized_non_upload_request_is_rejected(client):
    body = b'{"email": "' + b"a" * (64 * 1024) + b'"}'
    response = client.post(f"{API}/auth/login", content=body, headers={"content-type": "application/json"})
    expect_error(response, 413, "REQUEST_TOO_LARGE")


def test_client_ip_prefers_forwarded_address_from_internal_peer(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert client_ip(request_from("172.18.0.2", "203.0.113.9")) == "203.0.113.9"
    assert client_ip(request_from("127.0.0.1", "198.51.100.4")) == "198.51.100.4"


def test_client_ip_ignores_forwarded_address_from_public_peer(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert client_ip(request_from("8.8.8.8", "203.0.113.9")) == "8.8.8.8"


def test_client_ip_ignores_malformed_forwarded_address(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert client_ip(request_from("10.0.0.5", "not-an-ip")) == "10.0.0.5"


def test_client_ip_normalises_ipv4_mapped_addresses(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert client_ip(request_from("::ffff:10.0.0.5", "::ffff:203.0.113.9")) == "203.0.113.9"


def test_client_ip_falls_back_when_the_peer_is_unknown(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert client_ip(request_from(None, "203.0.113.9")) == "unknown"
    assert client_ip(request_from("10.0.0.5")) == "10.0.0.5"


def test_login_throttle_separates_clients_behind_an_internal_proxy(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    recorder = RateRecorder()
    runtime = SimpleNamespace(rate=recorder)
    throttle(request_from("172.18.0.2", "203.0.113.9"), runtime, "login", "renter@example.com")
    throttle(request_from("172.18.0.2", "198.51.100.4"), runtime, "login", "renter@example.com")
    assert "203.0.113.9" in recorder.keys and "198.51.100.4" in recorder.keys
    assert len(set(recorder.keys)) == 4


def test_login_throttle_ignores_spoofed_header_from_public_peer(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    first, second = RateRecorder(), RateRecorder()
    throttle(request_from("8.8.8.8", "203.0.113.9"), SimpleNamespace(rate=first), "login", "renter@example.com")
    throttle(request_from("8.8.8.8", "198.51.100.4"), SimpleNamespace(rate=second), "login", "renter@example.com")
    assert first.keys == second.keys


def test_local_proxy_header_never_sets_client_identity(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    assert client_ip(request_from("172.18.0.2", "203.0.113.9")) == "172.18.0.2"
    assert client_ip(request_from("127.0.0.1", "198.51.100.4")) == "127.0.0.1"
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "development")
    assert client_ip(request_from("172.18.0.2", "203.0.113.9")) == "172.18.0.2"


def test_vercel_rejects_multiple_and_scoped_addresses(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    peer = "172.18.0.2"
    assert client_ip(request_from(peer, "203.0.113.9, 198.51.100.4")) == peer
    assert client_ip(request_from(peer, "fe80::1%eth0")) == peer
    scope = {"type": "http", "client": (peer, 1234), "headers": [
        (IP_HEADER.encode(), b"203.0.113.9"), (IP_HEADER.encode(), b"198.51.100.4"),
    ]}
    assert client_ip(Request(scope)) == peer


def test_register_throttle_ignores_spoofing_on_local_proxy(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    first, second = RateRecorder(), RateRecorder()
    throttle(request_from("172.18.0.2", "203.0.113.9"), SimpleNamespace(rate=first), "register", "renter@example.com")
    throttle(request_from("172.18.0.2", "198.51.100.4"), SimpleNamespace(rate=second), "register", "renter@example.com")
    assert first.keys == second.keys
    assert first.keys[0] == "172.18.0.2"


def test_document_list_query_count_does_not_grow_with_documents(client, app):
    register(client)
    owner = data(client.get(f"{API}/auth/me"))["user_id"]
    runtime = app.state.runtime

    def add_documents(count: int):
        with runtime.db.begin() as db:
            for index in range(count):
                db.add(Document(owner_id=owner, filename=f"synthetic-{index}.pdf", kind="pdf", status="ready",
                                mime_type="application/pdf", size_bytes=1, page_count=1))

    def list_queries() -> int:
        statements = []

        def count(*_):
            statements.append(1)

        event.listen(runtime.engine, "before_cursor_execute", count)
        try:
            assert data(client.get(f"{API}/documents"))["items"]
        finally:
            event.remove(runtime.engine, "before_cursor_execute", count)
        return len(statements)

    add_documents(1)
    few = list_queries()
    add_documents(6)
    many = list_queries()
    assert few == many
