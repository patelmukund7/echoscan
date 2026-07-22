"""
EchoScan Edge – GET /health
Returns the operational status of the API and its dependencies.
"""

from datetime import datetime

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.models.response_models import HealthResponse
from app.utils.logger import logger

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="API Health Check",
    description=(
        "Returns the current operational status of the EchoScan Edge API, "
        "including model backend, version, and timestamp."
    ),
)
async def health_check(
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """
    Lightweight liveness probe.
    Used by the frontend and deployment monitors to confirm the API is up.
    """
    logger.debug("Health check requested.")
    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        model_backend=settings.MODEL_BACKEND,
        timestamp=datetime.utcnow(),
        details={
            "target_sample_rate": settings.TARGET_SAMPLE_RATE,
            "n_mfcc": settings.N_MFCC,
            "upload_dir": str(settings.UPLOAD_DIR),
        },
    )
