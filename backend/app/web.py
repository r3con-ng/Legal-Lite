import logging
import os
from ipaddress import IPv4Network, IPv6Address, IPv6Network, ip_address
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException

from .config import Settings
from .db import Analysis, Document, Report, as_utc, utcnow
from .runtime import Runtime

log = logging.getLogger("legal_lite")

MESSAGES: dict[str, tuple[int, str]] = {
    "AUTH_REQUIRED": (401, "Sign in to continue."),
    "INVALID_CREDENTIALS": (401, "The email or password is incorrect."),
    "ACCOUNT_EXISTS": (409, "An account with this email already exists."),
    "ORIGIN_NOT_ALLOWED": (403, "This site cannot change your workspace."),
    "NOT_FOUND": (404, "This resource was not found."),
    "RATE_LIMITED": (429, "Too many requests or jobs. Wait a moment and try again."),
    "INVALID_REQUEST": (400, "The request could not be read."),
    "VALIDATION_ERROR": (422, "Check the required fields and try again."),
    "INTERNAL_ERROR": (500, "Something went wrong. Try again later."),
    "FILE_TOO_LARGE": (413, "The file is larger than the configured upload limit."),
    "REQUEST_TOO_LARGE": (413, "The request is too large."),
    "EMPTY_FILE": (422, "The file is empty."),
    "UNSUPPORTED_FILE": (415, "Choose a PDF or DOCX file with a matching format."),
    "ENCRYPTED_PDF": (422, "Password-protected PDFs are not supported."),
    "INVALID_PDF": (422, "The PDF could not be read. Export a fresh copy and try again."),
    "INVALID_DOCX": (422, "The DOCX could not be read. Export a standard Word document and try again."),
    "DOCX_EXPANSION_LIMIT": (413, "The DOCX expands beyond the allowed size."),
    "PAGE_LIMIT_EXCEEDED": (413, "The document has too many pages."),
    "EXTRACTED_TEXT_LIMIT": (413, "The document has too much text to review."),
    "EXTRACTION_TIMEOUT": (422, "Reading this document took too long. Try a smaller file."),
    "DOCUMENT_NOT_READY": (409, "Wait for readable text before starting an analysis."),
    "ANALYSIS_NOT_READY": (409, "Wait for the running analysis to complete, then try again."),
    "REPORT_NOT_READY": (409, "Wait for the report to finish generating."),
    "CLOUD_CONSENT_REQUIRED": (403, "Explicit consent is required for this cloud analysis."),
    "CLOUD_UNAVAILABLE": (503, "The cloud provider is not configured."),
    "MODEL_UNAVAILABLE": (503, "The requested model is unavailable or did not return a usable response."),
    "PREVIEW_UNAVAILABLE": (422, "A visual preview could not be rendered. Use extracted text instead."),
}


def describe(code: str) -> tuple[str, int, str]:
    """Normalise an unknown code to INTERNAL_ERROR so responses never leave the registry."""
    if code in MESSAGES:
        return code, *MESSAGES[code]
    log.error("unknown_error_code code=%s", code)
    return "INTERNAL_ERROR", *MESSAGES["INTERNAL_ERROR"]


class APIError(HTTPException):
    def __init__(self, code: str):
        self.code, status, message = describe(code)
        super().__init__(status, message, headers={"Retry-After": "30"} if status == 429 else None)


def error_response(request: Request, code: str, status: int | None = None, headers=None) -> JSONResponse:
    code, default, message = describe(code)
    return JSONResponse({"error": {"code": code, "message": message, "details": []},
                         "meta": {"request_id": request.state.request_id}}, status or default, headers=headers)


def ok(request: Request, data):
    return {"data": data, "meta": {"request_id": request.state.request_id, "api_version": "v1"}}


def get_runtime(request: Request) -> Runtime:
    return request.app.state.runtime


RT = Annotated[Runtime, Depends(get_runtime)]


def require_document(db, document_id: UUID | str, owner: str, *, lock: bool = False) -> Document:
    query = select(Document).where(Document.id == str(document_id), Document.owner_id == owner)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise APIError("NOT_FOUND")
    return row


def require_analysis(db, analysis_id: UUID | str, owner: str, *, lock_document: bool = False) -> Analysis:
    query = select(Analysis).join(Document).where(Analysis.id == str(analysis_id), Document.owner_id == owner)
    row = db.scalar(query.with_for_update(of=Document) if lock_document else query)
    if row is None:
        raise APIError("NOT_FOUND")
    return row


def require_report(db, report_id: UUID, owner: str) -> tuple[Report, str]:
    row = db.execute(select(Report, Analysis.document_id).join(Analysis).join(Document)
                     .where(Report.id == str(report_id), Document.owner_id == owner)).first()
    if row is None or as_utc(row[0].expires_at) <= utcnow():
        raise APIError("NOT_FOUND")
    return row[0], row[1]


IP_HEADER = "x-legal-lite-client-ip"
_INTERNAL_NETWORKS = (
    IPv4Network("10.0.0.0/8"), IPv4Network("172.16.0.0/12"), IPv4Network("192.168.0.0/16"),
    IPv4Network("127.0.0.0/8"), IPv4Network("169.254.0.0/16"),
    IPv6Network("::1/128"), IPv6Network("fc00::/7"), IPv6Network("fe80::/10"),
)


def internal_address(host: str) -> bool:
    """True only for loopback, link-local, or private-network peers (not TEST-NET or public ranges)."""
    try:
        address = ip_address(host)
    except ValueError:
        return False
    address = (address.ipv4_mapped if isinstance(address, IPv6Address) else None) or address
    return any(address in network for network in _INTERNAL_NETWORKS)


def client_ip(request: Request) -> str:
    """Honour the frontend's header only on the private Vercel service binding.

    Internal peer addresses alone do not establish proxy identity. Local Compose uses the
    observed peer (Caddy/Uvicorn supplies it in the HTTPS overlay).
    """
    peer = request.client.host if request.client else ""
    values = request.headers.getlist(IP_HEADER)
    forwarded = values[0].strip() if len(values) == 1 else ""
    hosted = os.environ.get("VERCEL") == "1" and os.environ.get("VERCEL_ENV") in {"preview", "production"}
    if hosted and forwarded and "%" not in forwarded and internal_address(peer):
        try:
            address = ip_address(forwarded)
        except ValueError:
            pass
        else:
            return str((address.ipv4_mapped if isinstance(address, IPv6Address) else None) or address)
    return peer or "unknown"


class RequestGuard:
    """Request IDs, safe errors, CSRF checks, and a byte limit even for streamed bodies."""

    def __init__(self, app, settings: Settings, upload_path: str):
        self.app = app
        self.origins = set(settings.cors_origins)
        self.upload_path = upload_path
        self.upload_cap = settings.max_upload_bytes + 64 * 1024  # multipart headers/fields
        self.hosted = settings.hosted

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        request = Request(scope, receive)
        headers = Headers(scope=scope)
        uploaded = scope["path"].rstrip("/") == self.upload_path
        cap = self.upload_cap if uploaded else 64 * 1024
        seen, started, response_status = 0, False, 500

        async def bounded_receive():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > cap:
                raise APIError("FILE_TOO_LARGE" if uploaded else "REQUEST_TOO_LARGE")
            return message

        async def secure_send(message):
            nonlocal started, response_status
            if message["type"] == "http.response.start":
                started, response_status = True, message["status"]
                values = MutableHeaders(scope=message)
                values["X-Request-ID"] = request_id
                values["Cache-Control"] = "no-store"
                values["X-Content-Type-Options"] = "nosniff"
                values["Referrer-Policy"] = "no-referrer"
            await send(message)

        try:
            if scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
                origin = headers.get("origin")
                if origin is not None and origin not in self.origins:
                    raise APIError("ORIGIN_NOT_ALLOWED")
                if origin is None and headers.get("sec-fetch-site") == "cross-site":
                    raise APIError("ORIGIN_NOT_ALLOWED")
                length = headers.get("content-length", "0")
                if not length.isascii() or not length.isdecimal() or len(length) > 15:
                    raise APIError("INVALID_REQUEST")
                if int(length) > cap:
                    raise APIError("FILE_TOO_LARGE" if uploaded else "REQUEST_TOO_LARGE")
            await self.app(scope, bounded_receive, secure_send)
        except APIError as exc:
            if not started:
                await error_response(request, exc.code, headers=exc.headers)(scope, receive, secure_send)
        except Exception as exc:
            # Do not log reprs/tracebacks: validation/provider errors can contain private payloads.
            log.error("request_failed request_id=%s type=%s", request_id, type(exc).__name__)
            if not started:
                await error_response(request, "INTERNAL_ERROR")(scope, receive, secure_send)
        finally:
            log.info("request_finished request_id=%s status=%d", request_id, response_status)
            if self.hosted and scope["path"].startswith("/api/v1/"):
                await request.app.state.runtime.maintain_after_request()
