from contextlib import asynccontextmanager

import anyio
import pymupdf
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from . import auth, chat, documents, reviews
from .config import Settings
from .runtime import CapacityError, Runtime, log
from .schemas import Capabilities, Envelope, ErrorEnvelope
from .web import RT, APIError, RequestGuard, error_response, ok

API_PREFIX = "/api/v1"
UPLOAD_PATH = f"{API_PREFIX}{documents.router.prefix}/upload"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pymupdf.TOOLS.mupdf_display_errors(False)
        pymupdf.TOOLS.mupdf_display_warnings(False)
        runtime = app.state.runtime = Runtime(config)

        async def maintenance():
            while True:
                await anyio.sleep(900)
                try:
                    await anyio.to_thread.run_sync(runtime.maintenance)
                except Exception as exc:
                    log.error("maintenance_failed type=%s", type(exc).__name__)

        try:
            await anyio.to_thread.run_sync(runtime.initialize)
            if config.hosted:
                yield
            else:
                async with anyio.create_task_group() as group:
                    group.start_soon(maintenance)
                    yield
                    group.cancel_scope.cancel()
        finally:
            runtime.engine.dispose()

    app = FastAPI(title="Legal Lite", summary="Private, evidence-linked rental agreement understanding.", version="1.0.0",
                  lifespan=lifespan, docs_url=None if config.app_env == "production" else "/docs", redoc_url=None,
                  openapi_url=None if config.app_env == "production" else "/openapi.json")
    app.add_middleware(RequestGuard, settings=config, upload_path=UPLOAD_PATH)
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "HEAD", "POST", "DELETE"], allow_headers=["Content-Type"],
                       expose_headers=["X-Request-ID", "Content-Disposition"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _):
        return error_response(request, "VALIDATION_ERROR")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = exc.code if isinstance(exc, APIError) else {404: "NOT_FOUND", 422: "VALIDATION_ERROR"}.get(
            exc.status_code, "INVALID_REQUEST")
        return error_response(request, code, exc.status_code, exc.headers)

    @app.exception_handler(CapacityError)
    async def rate_error(request: Request, _):
        return error_response(request, "RATE_LIMITED", headers={"Retry-After": "30"})

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    def ready(runtime: RT):
        with runtime.db() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ready"}

    @app.get("/api/v1/capabilities", response_model=Envelope[Capabilities], tags=["Configuration"])
    def capabilities(request: Request):
        return ok(request, Capabilities(max_upload_mb=config.upload_limit_mb, max_document_pages=config.max_document_pages,
                  cloud_available=config.cloud_available, cloud_display_name=config.cloud_display_name if config.cloud_available else None))

    for router in (auth.router, documents.router, reviews.router, chat.router):
        app.include_router(router, prefix=API_PREFIX, responses={422: {"model": ErrorEnvelope}})
    return app


app = create_app()
