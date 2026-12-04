"""
PrescriptIQ API — public medicine price & composition information for patients.

Runs on a free-tier container (~60 MB RAM): all medicine data is local SQLite,
the only external service is the Groq free tier for reading photos and voice.
"""
import logging
import os
import threading
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("prescriptiq")

VERSION = "2.0.0"
_ready = threading.Event()
_ready_lock = threading.Lock()


def _prepare_data() -> None:
    """Idempotent. Long-running servers call it at startup; serverless on first request."""
    if _ready.is_set():
        return
    with _ready_lock:
        if _ready.is_set():
            return
        from lib import drugdb
        if not drugdb.DB_PATH.exists():
            logger.info("drugs.db missing — building it (first boot, ~20 s)")
            from scripts.build_drug_db import main as build
            build()
        drugdb.warm()
        _ready.set()
        logger.info("Medicine data ready")


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=_prepare_data, daemon=True).start()
    yield


app = FastAPI(title="PrescriptIQ API", version=VERSION, lifespan=lifespan,
              docs_url="/docs" if os.getenv("ENV") != "production" else None, redoc_url=None)

_origins = [o.strip() for o in os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:4173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_credentials=False,
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def headers_and_readiness(request: Request, call_next):
    if request.url.path.startswith("/api/") and not _ready.is_set():
        from starlette.concurrency import run_in_threadpool
        try:
            await run_in_threadpool(_prepare_data)
        except Exception:
            logger.exception("Data preparation failed")
            return JSONResponse(status_code=503, content={
                "error": True, "code": "WARMING_UP", "message": "Starting up — please retry in a few seconds.",
                "recoverable": True, "fallback_action": "retry"})
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = resp.headers.get("Cache-Control", "no-store")
    return resp


def _err(status: int, code: str, message: str, fallback: str = "retry") -> JSONResponse:
    return JSONResponse(status_code=status, content={
        "error": True, "code": code, "message": message, "recoverable": True, "fallback_action": fallback})


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return _err(exc.status_code, "HTTP_ERROR", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    return _err(422, "VALIDATION_ERROR", "Some of the information sent was not valid.", "none")


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    logger.exception("Unhandled error")
    return _err(500, "INTERNAL_ERROR", "Something went wrong on our side. Please try again.")


from routers.diagnostics import router as diagnostics_router  # noqa: E402
from routers.icmr import router as icmr_router  # noqa: E402
from routers.ocr import router as ocr_router  # noqa: E402
from routers.resolve import router as resolve_router  # noqa: E402
from routers.voice import router as voice_router  # noqa: E402
from routers.whatsapp import router as whatsapp_router  # noqa: E402

for r in (ocr_router, voice_router, resolve_router, diagnostics_router, icmr_router, whatsapp_router):
    app.include_router(r, prefix="/api")


@app.get("/api/medicines/autocomplete")
def autocomplete(q: str = ""):
    from lib import drugdb
    return {"results": [r["name"] for r in drugdb.autocomplete(q)], "items": drugdb.autocomplete(q)}


@app.get("/health")
def health():
    meta = {}
    if _ready.is_set():
        from lib import drugdb
        meta = drugdb.metadata()
    return {
        "status": "ok" if _ready.is_set() else "starting",
        "version": VERSION,
        "brands": meta.get("brands_count"),
        "jan_aushadhi_products": meta.get("ja_count"),
        "data_built_at": meta.get("built_at"),
        "ocr_configured": bool(os.getenv("GROQ_API_KEY")),
        "whatsapp_configured": bool(os.getenv("TWILIO_ACCOUNT_SID")),
    }


@app.get("/")
def index():
    return {"product": "PrescriptIQ API", "version": VERSION, "health": "/health",
            "disclaimer": "Public information only. Not medical advice."}
