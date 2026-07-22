"""
EchoScan Edge – FastAPI Application Entry Point
Wires together:
  • CORS middleware
  • API router registration
  • Startup / shutdown lifespan hooks
  • Global exception handler
  • OpenAPI metadata
"""
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"  # Fix for OpenBLAS memory allocation crash on Windows

import app.numba_mock  # MUST BE FIRST to mock numba before librosa imports it

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import analyze, health, inspection
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()


# ─── Lifespan ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application startup and shutdown lifecycle.
    Runs once: before the server starts accepting requests (startup)
    and once when it shuts down.
    """
    # ── Startup ──────────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info(" %s  v%s", settings.APP_NAME, settings.APP_VERSION)
    logger.info(" Model backend : %s", settings.MODEL_BACKEND)
    logger.info(" Upload dir    : %s", settings.UPLOAD_DIR)
    logger.info(" Sample rate   : %d Hz", settings.TARGET_SAMPLE_RATE)
    logger.info("=" * 60)

    # Ensure uploads directory exists
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    yield   # ← Server is running and handling requests

    # ── Shutdown ─────────────────────────────────────────────────────────────
    logger.info("EchoScan Edge API shutting down.")


# ─── FastAPI App ──────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-Powered Acoustic Structural Inspection API.\n\n"
        "Analyzes WAV recordings of tap sounds to detect hidden structural "
        "anomalies in materials such as carbon fiber, fiberglass, and composites.\n\n"
        "**Pipeline**: WAV Upload → Preprocessing → Feature Extraction "
        "(Waveform / FFT / Mel Spectrogram / MFCC) → AI Prediction → JSON Response"
    ),
    contact={
        "name": "EchoScan Edge Team",
        "url": "https://github.com/echoscan-edge",
    },
    license_info={
        "name": "MIT",
    },
    openapi_tags=[
        {"name": "Health",     "description": "API liveness and status checks."},
        {"name": "Inspection", "description": "Session management."},
        {"name": "Analysis",   "description": "Acoustic analysis and AI prediction."},
    ],
    lifespan=lifespan,
)


# ─── CORS ─────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Global Exception Handler ─────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Catch-all for any unhandled exception.
    Returns a clean JSON error instead of a raw 500 traceback.
    """
    logger.error(
        "Unhandled exception on %s %s: %s",
        request.method, request.url.path, exc,
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.DEBUG else "See server logs.",
        },
    )


# ─── Router Registration ──────────────────────────────────────────────────────

app.include_router(health.router)
app.include_router(inspection.router)
app.include_router(analyze.router)


# ─── Root redirect ────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} v{settings.APP_VERSION}",
        "docs": "/docs",
        "health": "/health",
    }
