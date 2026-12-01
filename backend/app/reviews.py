from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request, Response
from sqlalchemy import select

from .auth import Owner
from .db import Analysis, LegalChunk, LegalSource, Report, new_id, utcnow
from .intelligence import translate_text
from .models import InvalidModelOutput, ModelUnavailable
from .runtime import (
    CapacityError,
    analysis_info,
    get_clauses,
    get_observations,
    latest_analysis,
    report_info,
)
from .schemas import (
    AnalysisInfo,
    AnalysisJob,
    AnalyzeRequest,
    ClauseInfo,
    Envelope,
    LegalSourceInfo,
    ObservationInfo,
    ReportInfo,
    TranslationInfo,
    TranslationRequest,
)
from .sources import source_info
from .web import RT, APIError, ok, require_analysis, require_document, require_report

router = APIRouter(tags=["Reviews"])


@router.post("/documents/{document_id}/analyze", status_code=202, response_model=Envelope[AnalysisJob])
def start_analysis(document_id: UUID, data: AnalyzeRequest, request: Request, runtime: RT, owner: Owner,
                   background: BackgroundTasks):
    runtime.rate.check("analyze", owner.id, 8)
    with runtime.lock, runtime.db() as db:
        doc = require_document(db, document_id, owner.id, lock=True)
        if doc.status != "ready":
            raise APIError("DOCUMENT_NOT_READY")
        if data.inference.provider == "cloud":
            if not data.inference.cloud_consent:
                raise APIError("CLOUD_CONSENT_REQUIRED")
            if runtime.cloud is None:
                raise APIError("CLOUD_UNAVAILABLE")
        old = latest_analysis(db, doc.id)
        if old is not None and old.status in {"queued", "processing"}:
            if old.options != data.model_dump():
                raise APIError("ANALYSIS_NOT_READY")
            return ok(request, AnalysisJob(analysis_id=old.id, status=old.status))
        with runtime.reservation(background) as submit:
            row = Analysis(id=new_id(), document_id=doc.id, options=data.model_dump(), status="queued")
            db.add(row)
            db.commit()
            submit(runtime.analysis_job, row.id)
        return ok(request, AnalysisJob(analysis_id=row.id, status=row.status))


@router.get("/analyses/{analysis_id}", response_model=Envelope[AnalysisInfo])
def get_analysis(analysis_id: UUID, request: Request, runtime: RT, owner: Owner):
    with runtime.db() as db:
        return ok(request, analysis_info(db, require_analysis(db, analysis_id, owner.id)))


@router.get("/analyses/{analysis_id}/clauses", response_model=Envelope[list[ClauseInfo]])
def list_clauses(analysis_id: UUID, request: Request, runtime: RT, owner: Owner):
    with runtime.db() as db:
        analysis = require_analysis(db, analysis_id, owner.id)
        if analysis.status != "completed":
            raise APIError("ANALYSIS_NOT_READY")
        return ok(request, get_clauses(db, analysis.id))


@router.get("/analyses/{analysis_id}/observations", response_model=Envelope[list[ObservationInfo]])
def list_observations(analysis_id: UUID, request: Request, runtime: RT, owner: Owner):
    with runtime.db() as db:
        analysis = require_analysis(db, analysis_id, owner.id)
        if analysis.status != "completed":
            raise APIError("ANALYSIS_NOT_READY")
        return ok(request, get_observations(db, analysis.id))


@router.get("/legal-sources/{source_id}", response_model=Envelope[LegalSourceInfo])
def legal_source(source_id: str, request: Request, runtime: RT):
    with runtime.db() as db:
        row = db.execute(select(LegalSource, LegalChunk).join(LegalChunk).where(LegalSource.id == source_id)).first()
        if not row:
            raise APIError("NOT_FOUND")
        return ok(request, source_info(*row))


@router.post("/translate", response_model=Envelope[TranslationInfo])
def translate(data: TranslationRequest, request: Request, runtime: RT, owner: Owner):
    runtime.rate.check("translate", owner.id, 10)
    if not runtime.gate.acquire(blocking=False):
        raise CapacityError
    try:
        return ok(request, translate_text(data, runtime.local))
    except (ModelUnavailable, InvalidModelOutput) as exc:
        raise APIError("MODEL_UNAVAILABLE") from exc
    finally:
        runtime.gate.release()


@router.post("/analyses/{analysis_id}/reports", status_code=202, response_model=Envelope[ReportInfo])
def start_report(analysis_id: UUID, request: Request, runtime: RT, owner: Owner, background: BackgroundTasks):
    runtime.rate.check("report", owner.id, 8)
    with runtime.lock, runtime.db() as db:
        analysis = require_analysis(db, analysis_id, owner.id, lock_document=True)
        if analysis.status != "completed":
            raise APIError("ANALYSIS_NOT_READY")
        row = db.scalar(select(Report).where(Report.analysis_id == analysis.id, Report.expires_at > utcnow(),
              Report.status.in_(["queued", "processing", "completed"])).order_by(Report.created_at.desc()).limit(1))
        if row:
            return ok(request, report_info(row))
        with runtime.reservation(background) as submit:
            row = Report(id=new_id(), analysis_id=analysis.id, status="queued",
                         expires_at=utcnow() + timedelta(hours=runtime.settings.report_hours))
            db.add(row)
            if runtime.storage.is_remote:
                runtime.stage_blob_write(db, runtime.storage.report(analysis.document_id, row.id))
            db.commit()
            submit(runtime.report_job, row.id)
        return ok(request, report_info(row))


@router.get("/reports/{report_id}", response_model=Envelope[ReportInfo])
def report_status(report_id: UUID, request: Request, runtime: RT, owner: Owner):
    with runtime.db() as db:
        report, _ = require_report(db, report_id, owner.id)
        return ok(request, report_info(report))


@router.get("/reports/{report_id}/download", responses={200: {"content": {"application/pdf": {}}}}, response_class=Response)
def download(report_id: UUID, runtime: RT, owner: Owner):
    with runtime.lock, runtime.db() as db:
        report, document_id = require_report(db, report_id, owner.id)
        if report.status != "completed":
            raise APIError("REPORT_NOT_READY")
        try:
            data = runtime.storage.read(runtime.storage.report(document_id, report.id))
        except FileNotFoundError as exc:
            raise APIError("NOT_FOUND") from exc
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="legal-lite-review.pdf"'})
