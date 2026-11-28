import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, select, update

from .config import Settings
from .db import (
    Analysis,
    AuthSession,
    Base,
    Clause,
    Document,
    DocumentPage,
    LegalChunk,
    LegalSource,
    Observation,
    Report,
    as_utc,
    make_engine,
    session_factory,
    utcnow,
)
from .extraction import DocumentError, Page, extract
from .intelligence import analyze_pages
from .models import ModelUnavailable, Ollama, OpenAI
from .reports import create_pdf
from .schemas import AnalysisInfo, AnalyzeRequest, ClauseInfo, ObservationInfo, ReportInfo
from .sources import retrieve_legal, seed_sources, source_info
from .storage import Storage

log = logging.getLogger("legal_lite")


class CapacityError(Exception):
    pass


class RateLimiter:
    def __init__(self):
        self.lock = threading.Lock()
        self.windows: dict[tuple[str, str], deque] = defaultdict(deque)
        self.prune_at = 0.0

    def check(self, action: str, key: str, limit: int, seconds: int = 60) -> None:
        now = time.monotonic()
        with self.lock:
            if now >= self.prune_at:
                self.windows = defaultdict(deque, {k: v for k, v in self.windows.items() if v and v[-1] > now})
                self.prune_at = now + 60
            window = self.windows[action, key]
            while window and window[0] <= now:
                window.popleft()
            if len(window) >= limit:
                raise CapacityError
            window.append(now + seconds)


class Runtime:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = make_engine(settings.database_url)
        self.db = session_factory(self.engine)
        self.storage = Storage(settings.upload_dir)
        self.ollama = Ollama(settings)
        self.local = self.ollama if settings.ollama_enabled else None
        self.cloud = OpenAI(settings) if settings.cloud_available else None
        self.lock = threading.RLock()
        self.gate = threading.BoundedSemaphore(settings.job_slots)
        self.rate = RateLimiter()

    def initialize(self):
        self.storage.prepare()
        if self.engine.dialect.name == "sqlite":
            with self.engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA journal_mode=WAL")
            Base.metadata.create_all(self.engine)
        with self.db.begin() as db:
            seed_sources(db)
            for model, pending in ((Document, ["uploaded", "processing"]), (Analysis, ["queued", "processing"]),
                                   (Report, ["queued", "processing"])):
                db.execute(update(model).where(model.status.in_(pending)).values(status="failed", error_code="JOB_INTERRUPTED"))
        self.maintenance(reconcile=True)

    def maintenance(self, reconcile: bool = False):
        with self.lock, self.db.begin() as db:
            if reconcile and not self.storage.is_remote:
                for directory in self.storage.root.iterdir():
                    key = directory.name.removeprefix(".deleting-")
                    try:
                        if str(UUID(key)) != key or not directory.is_dir() or directory.is_symlink():
                            continue
                    except ValueError:
                        continue
                    active = self.storage.directory(key)
                    if not db.get(Document, key):
                        self.storage.purge(directory)
                    elif active != directory and not active.exists():
                        directory.rename(active)
                    elif active != directory:
                        self.storage.purge(directory)
            expired = db.execute(select(Report, Analysis.document_id).join(Analysis).where(Report.expires_at <= utcnow()))
            for report, doc_id in expired:
                self.storage.remove(self.storage.report(doc_id, report.id))
                db.delete(report)
            db.execute(delete(AuthSession).where(AuthSession.expires_at <= utcnow()))

    @contextmanager
    def reservation(self, background):
        if not self.gate.acquire(blocking=False):
            raise CapacityError
        submitted = False

        def submit(fn, *args):
            nonlocal submitted
            background.add_task(self.run, fn, *args)
            submitted = True

        try:
            yield submit
        finally:
            if not submitted:
                self.gate.release()

    def run(self, fn, *args):
        try:
            fn(*args)
        finally:
            self.gate.release()

    def mark_failed(self, model, identifier: str, code: str):
        with self.lock, self.db.begin() as db:
            if row := db.get(model, identifier):
                row.status, row.error_code = "failed", code

    def extract_job(self, identifier: str):
        try:
            with self.lock, self.db.begin() as db:
                if not (doc := db.get(Document, identifier)):
                    return
                doc.status = "processing"
                data = self.storage.read(self.storage.original(identifier))
            pages = extract(data, doc.kind, self.settings, doc.language_hint)
            with self.lock, self.db.begin() as db:
                if row := db.get(Document, identifier):
                    db.add_all(DocumentPage(document_id=identifier, **vars(page)) for page in pages)
                    row.page_count = len(pages)
                    row.status = "ready" if any(page.text for page in pages) else "failed"
                    row.error_code = None if row.status == "ready" else "NO_READABLE_TEXT"
        except DocumentError as exc:
            self.mark_failed(Document, identifier, exc.code)
        except Exception as exc:
            log.error("extraction_failed type=%s", type(exc).__name__)
            self.mark_failed(Document, identifier, "EXTRACTION_FAILED")

    def analysis_job(self, identifier: str):
        try:
            with self.lock, self.db.begin() as db:
                if not (analysis := db.get(Analysis, identifier)):
                    return
                analysis.status = "processing"
                rows = db.scalars(select(DocumentPage).where(DocumentPage.document_id == analysis.document_id)
                                  .order_by(DocumentPage.page_number)).all()
            pages = [Page(row.page_number, row.text, row.extraction_method, row.quality, row.native_text,
                          row.ocr_text, row.ocr_confidence) for row in rows]
            options = AnalyzeRequest.model_validate(analysis.options)

            def lookup(query: str):
                with self.db() as db:
                    return [hit.source for hit in retrieve_legal(db, query, limit=2)]

            result = analyze_pages(pages, options, self.local if options.inference.provider == "local" else self.cloud,
                                   lookup, self.settings)
            with self.lock, self.db.begin() as db:
                if not (row := db.get(Analysis, identifier)):
                    return
                for clause in result.clauses:
                    values = clause.model_dump(mode="json", exclude={"clause_id"})
                    db.add(Clause(id=str(clause.clause_id), analysis_id=identifier, **values))
                db.flush()
                for item in result.observations:
                    db.add(Observation(id=str(item.observation_id), clause_id=str(item.clause_id),
                                       details=item.model_dump(mode="json", exclude={"observation_id", "clause_id"})))
                row.status, row.summary = "completed", result.summary
                row.completed_at, row.used_fallback = utcnow(), result.used_fallback
                row.model_provider, row.model_name = result.model_provider, result.model_name
        except ModelUnavailable:
            self.mark_failed(Analysis, identifier, "MODEL_UNAVAILABLE")
        except Exception as exc:
            log.error("analysis_failed type=%s", type(exc).__name__)
            self.mark_failed(Analysis, identifier, "ANALYSIS_FAILED")

    def report_job(self, identifier: str):
        file_path = None
        try:
            with self.lock, self.db.begin() as db:
                if not (report := db.get(Report, identifier)):
                    return
                row = db.get(Analysis, report.analysis_id)
                doc = db.get(Document, row.document_id)
                report.status = "processing"
                clauses = get_clauses(db, row.id)
                analysis = analysis_info(db, row)
                sources = [source_info(src, chunk) for src, chunk in db.execute(select(LegalSource, LegalChunk)
                    .join(LegalChunk).where(LegalSource.id.in_(analysis.legal_source_ids)))]
            pdf = create_pdf(doc.filename, analysis, clauses, sources, self.settings.report_font_dir)
            with self.lock, self.db.begin() as db:
                if row := db.get(Report, identifier):
                    file_path = self.storage.report(doc.id, identifier)
                    self.storage.write(file_path, pdf, content_type="application/pdf")
                    row.status, row.expires_at = "completed", utcnow() + timedelta(hours=self.settings.report_hours)
        except Exception as exc:
            if file_path is not None:
                self.storage.remove(file_path)
            log.error("report_failed type=%s", type(exc).__name__)
            self.mark_failed(Report, identifier, "REPORT_FAILED")


def latest_analysis(db, document_id: str, completed: bool = False) -> Analysis | None:
    query = select(Analysis).where(Analysis.document_id == document_id)
    if completed:
        query = query.where(Analysis.status == "completed")
    return db.scalar(query.order_by(Analysis.created_at.desc(), Analysis.id.desc()).limit(1))


def get_clauses(db, identifier: str) -> list[ClauseInfo]:
    return [ClauseInfo(clause_id=c.id, position=c.position, category=c.category, title=c.title,
                       page_start=c.page_start, page_end=c.page_end, offset_start=c.offset_start, offset_end=c.offset_end,
                       original_text=c.original_text, explanations=c.explanations)
            for c in db.scalars(select(Clause).where(Clause.analysis_id == identifier).order_by(Clause.position))]


def get_observations(db, identifier: str) -> list[ObservationInfo]:
    return [ObservationInfo(observation_id=row.id, clause_id=row.clause_id, **row.details)
            for row in db.scalars(select(Observation).join(Clause).where(Clause.analysis_id == identifier)
                                  .order_by(Clause.position, Observation.id))]


def analysis_info(db, row: Analysis) -> AnalysisInfo:
    ids = list(db.scalars(select(Clause.id).where(Clause.analysis_id == row.id).order_by(Clause.position)))
    observations = get_observations(db, row.id)
    sources = sorted({source for observation in observations for source in observation.legal_source_ids})
    return AnalysisInfo(analysis_id=row.id, document_id=row.document_id, status=row.status, options=row.options,
                        created_at=as_utc(row.created_at), completed_at=as_utc(row.completed_at) if row.completed_at else None,
                        model_provider=row.model_provider, model_name=row.model_name, used_fallback=row.used_fallback,
                        summary=row.summary, error_code=row.error_code, clause_ids=ids, observations=observations,
                        legal_source_ids=sources)


def report_info(row: Report) -> ReportInfo:
    return ReportInfo(report_id=row.id, status=row.status, expires_at=as_utc(row.expires_at), error_code=row.error_code)
