"""
EchoScan Edge – POST /start-inspection
Creates a new inspection session before audio capture begins.
The returned session_id should be passed to POST /analyze.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.models.request_models import StartInspectionRequest
from app.models.response_models import InspectionSession
from app.services.inspection_service import InspectionService
from app.utils.logger import logger

router = APIRouter(tags=["Inspection"])

# ─── Dependency provider ──────────────────────────────────────────────────────
# InspectionService is constructed once per request (stateless settings),
# but the in-memory store is managed at app level via the singleton pattern.
_inspection_svc: InspectionService | None = None


def get_inspection_service(
    settings: Settings = Depends(get_settings),
) -> InspectionService:
    """
    Return the shared InspectionService instance.
    The service is lazily created on first request and reused.
    """
    global _inspection_svc
    if _inspection_svc is None:
        _inspection_svc = InspectionService(settings)
    return _inspection_svc


# ─── Routes ──────────────────────────────────────────────────────────────────

@router.post(
    "/start-inspection",
    response_model=InspectionSession,
    status_code=status.HTTP_201_CREATED,
    summary="Start Inspection Session",
    description=(
        "Creates a new acoustic inspection session. "
        "Returns a session_id to track the inspection through the workflow. "
        "Pass this session_id when calling POST /analyze."
    ),
)
async def start_inspection(
    body: StartInspectionRequest,
    svc: InspectionService = Depends(get_inspection_service),
) -> InspectionSession:
    """
    Initialise a new inspection session.

    The session stores metadata (material, grid location, timestamp) and
    can be used to correlate multiple analyses in the future.
    """
    logger.info(
        "New inspection session | material=%s | grid=%s | inspector=%s",
        body.material.value, body.grid_location.value, body.inspector_id,
    )

    try:
        session = svc.create_session(
            material=body.material.value,
            grid_location=body.grid_location.value,
            inspector_id=body.inspector_id,
            notes=body.notes,
        )
    except Exception as exc:
        logger.error("Failed to create session: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create inspection session.",
        ) from exc

    return session
