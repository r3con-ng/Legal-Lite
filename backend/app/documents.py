from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request, Response
from sqlalchemy import and_, or_, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from .auth import Owner
from .db import Document, DocumentPage, as_utc, new_id
from .extraction import DOCX, PDF, DocumentError, preview_png, safe_filename, validate_upload
from .runtime import latest_analysis, log
from .schemas import DocumentInfo, DocumentList, Envelope, PageInfo, Uploaded
from .web import RT, APIError, ok, require_document

router = APIRouter(prefix="/documents", tags=["Documents"])


def info(db, doc: Document) -> DocumentInfo:
    latest = latest_analysis(db, doc.id)
    return DocumentInfo(document_id=doc.id, status=doc.status, filename=doc.filename, kind=doc.kind,
                        mime_type=doc.mime_type, size_bytes=doc.size_bytes, page_count=doc.page_count,
                        language_hint=doc.language_hint, created_at=as_utc(doc.created_at),
                        latest_analysis_id=latest.id if latest else None, error_code=doc.error_code)


@router.post("/upload", status_code=202, response_model=Envelope[Uploaded], openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"], "properties": {
            "file": {"type": "string", "format": "binary"},
            "language_hint": {"type": "string", "enum": ["en", "hi"]},
        },
    }}}},
})
async def upload(request: Request, runtime: RT, owner: Owner, background: BackgroundTasks):
    runtime.rate.check("upload", owner.id, 8)
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise APIError("UNSUPPORTED_FILE")
    async with request.form(max_files=1, max_fields=1, max_part_size=1024) as form:
        file, language = form.get("file"), form.get("language_hint")
        if form.keys() - {"file", "language_hint"} or not isinstance(file, UploadFile) or language not in (None, "en", "hi"):
            raise APIError("VALIDATION_ERROR")
        name = safe_filename(file.filename or "")
        content_type = file.content_type or ""
        raw = await file.read(runtime.settings.max_upload_bytes + 1)

    def save():
        with runtime.reservation(background) as submit:
            try:
                kind, page_count = validate_upload(raw, name, content_type, runtime.settings)
            except DocumentError as exc:
                raise APIError(exc.code) from exc
            identifier = new_id()
            path = runtime.storage.original(identifier)
            try:
                with runtime.lock, runtime.db.begin() as db:
                    media_type = "application/pdf" if kind == "pdf" else DOCX
                    runtime.storage.write(path, raw, content_type=media_type)
                    db.add(Document(id=identifier, owner_id=owner.id, filename=name, kind=kind, status="uploaded",
                                    mime_type=PDF if kind == "pdf" else DOCX, page_count=page_count,
                                    size_bytes=len(raw), language_hint=language))
            except Exception:
                directory = runtime.storage.directory(identifier)
                if runtime.storage.is_remote or directory.exists():
                    try:
                        runtime.storage.purge(directory)
                    except Exception as cleanup_error:
                        log.error("upload_cleanup_failed type=%s", type(cleanup_error).__name__)
                raise
            submit(runtime.extract_job, identifier)
            return Uploaded(document_id=identifier, status="uploaded", filename=name)

    return ok(request, await run_in_threadpool(save))


@router.get("", response_model=Envelope[DocumentList])
def list_documents(request: Request, runtime: RT, owner: Owner, limit: Annotated[int, Query(ge=1, le=50)] = 20,
                   cursor: UUID | None = None):
    with runtime.db() as db:
        query = select(Document).where(Document.owner_id == owner.id)
        if cursor:
            anchor = require_document(db, cursor, owner.id)
            query = query.where(or_(Document.created_at < anchor.created_at,
                                    and_(Document.created_at == anchor.created_at, Document.id < anchor.id)))
        rows = list(db.scalars(query.order_by(Document.created_at.desc(), Document.id.desc()).limit(limit + 1)))
        items = [info(db, row) for row in rows[:limit]]
    return ok(request, DocumentList(items=items, next_cursor=items[-1].document_id if len(rows) > limit else None))


@router.get("/{document_id}", response_model=Envelope[DocumentInfo])
def get_document(document_id: UUID, request: Request, runtime: RT, owner: Owner):
    with runtime.db() as db:
        return ok(request, info(db, require_document(db, document_id, owner.id)))


@router.get("/{document_id}/pages", response_model=Envelope[list[PageInfo]])
def get_pages(document_id: UUID, request: Request, runtime: RT, owner: Owner,
              page: Annotated[int | None, Query(ge=1)] = None):
    with runtime.db() as db:
        doc = require_document(db, document_id, owner.id)
        if doc.status in {"uploaded", "processing"}:
            raise APIError("DOCUMENT_NOT_READY")
        query = select(DocumentPage).where(DocumentPage.document_id == doc.id)
        if page is not None:
            query = query.where(DocumentPage.page_number == page)
        rows = db.scalars(query.order_by(DocumentPage.page_number)).all()
        if page is not None and not rows:
            raise APIError("NOT_FOUND")
        return ok(request, [PageInfo.model_validate(row, from_attributes=True) for row in rows])


@router.get("/{document_id}/pages/{page}/preview", responses={200: {"content": {"image/png": {}}}}, response_class=Response)
def preview(document_id: UUID, page: int, runtime: RT, owner: Owner):
    runtime.rate.check("preview", owner.id, 35)
    with runtime.lock, runtime.db() as db:
        doc = require_document(db, document_id, owner.id)
        if doc.kind != "pdf" or not doc.page_count or not 1 <= page <= doc.page_count:
            raise APIError("NOT_FOUND")
        data = runtime.storage.read(runtime.storage.original(doc.id))
    try:
        return Response(preview_png(data, page), media_type="image/png")
    except (DocumentError, RuntimeError, ValueError) as exc:
        raise APIError("PREVIEW_UNAVAILABLE") from exc


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: UUID, runtime: RT, owner: Owner):
    if runtime.storage.is_remote:
        with runtime.lock, runtime.db.begin() as db:
            doc = require_document(db, document_id, owner.id)
            identifier = doc.id
            db.delete(doc)
        try:
            runtime.storage.purge(runtime.storage.directory(identifier))
        except Exception as exc:
            log.error("deletion_cleanup_failed type=%s", type(exc).__name__)
        return Response(status_code=204)

    staged = None
    with runtime.lock:
        try:
            with runtime.db.begin() as db:
                doc = require_document(db, document_id, owner.id)
                staged = runtime.storage.stage_deletion(doc.id)
                db.delete(doc)
        except Exception:
            if staged:
                active, tombstone = staged
                tombstone.rename(active)
            raise
        if staged:
            try:
                runtime.storage.purge(staged[1])
            except OSError as exc:
                log.error("deletion_cleanup_failed type=%s", type(exc).__name__)  # startup reconciles tombstones
    return Response(status_code=204)
