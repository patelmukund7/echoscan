"""
EchoScan Edge – POST /analyze
Primary endpoint: accepts a WAV file + metadata, runs the full AI
pipeline, and returns the structural health prediction.
"""

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)

from app.config import Settings, get_settings
from app.feature_extraction.feature_extractor import FeatureExtractor
from app.ml.predictor import Predictor
from app.models.request_models import GridLocation, MaterialType
from app.models.response_models import AnalysisResponse
from app.preprocessing.audio_processor import AudioProcessor
from app.services.analysis_service import AnalysisService
from app.utils.file_utils import FileUtils
from app.utils.logger import logger

router = APIRouter(tags=["Analysis"])


# ─── Dependency providers ─────────────────────────────────────────────────────
# Each component is a singleton created once and reused across requests.

_file_utils: FileUtils | None = None
_audio_processor: AudioProcessor | None = None
_feature_extractor: FeatureExtractor | None = None
_predictor: Predictor | None = None
_analysis_service: AnalysisService | None = None


def get_analysis_service(
    settings: Settings = Depends(get_settings),
) -> AnalysisService:
    """
    Lazy singleton factory for AnalysisService.
    All sub-dependencies are also singletons, constructed once on first request.
    """
    global _file_utils, _audio_processor, _feature_extractor
    global _predictor, _analysis_service

    if _analysis_service is None:
        _file_utils        = _file_utils        or FileUtils(settings)
        _audio_processor   = _audio_processor   or AudioProcessor(settings)
        _feature_extractor = _feature_extractor or FeatureExtractor(settings)
        _predictor         = _predictor         or Predictor(settings)
        _analysis_service  = AnalysisService(
            settings=settings,
            file_utils=_file_utils,
            audio_processor=_audio_processor,
            feature_extractor=_feature_extractor,
            predictor=_predictor,
        )
        logger.info("AnalysisService singleton initialised.")

    return _analysis_service


# ─── Route ───────────────────────────────────────────────────────────────────

@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze Acoustic Recording",
    description=(
        "Accepts a WAV audio file along with the inspection material and "
        "grid location. Runs the full preprocessing → feature extraction → "
        "AI prediction pipeline and returns a structural health assessment."
    ),
)
async def analyze(
    # ── File upload ──────────────────────────────────────────────────────
    audio_file: UploadFile = File(
        ...,
        description="WAV recording of the tap sound. Max 10 MB.",
        media_type="audio/wav",
    ),
    # ── Form fields ──────────────────────────────────────────────────────
    material: MaterialType = Form(
        ...,
        description="Material type being inspected.",
        examples=["carbon-fiber"],
    ),
    grid_location: GridLocation = Form(
        ...,
        description="Selected 3×3 grid cell (e.g. B2).",
        examples=["B2"],
    ),
    session_id: str | None = Form(
        default=None,
        description="Optional session UUID from POST /start-inspection.",
    ),
    # ── Injected service ─────────────────────────────────────────────────
    svc: AnalysisService = Depends(get_analysis_service),
) -> AnalysisResponse:
    """
    Full acoustic inspection pipeline.

    **Workflow**:
    1. Validate and save the uploaded WAV file.
    2. Preprocess: mono → 16 kHz → normalize → trim silence.
    3. Extract features: waveform stats, FFT, Mel spectrogram, MFCC.
    4. Run AI prediction (mock or TensorFlow).
    5. Return structured JSON result.

    **Returns**:
    ```json
    {
      "status":       "Healthy",
      "confidence":   94.2,
      "risk":         "Low",
      "selectedGrid": "B2",
      ...
    }
    ```
    """
    logger.info(
        "POST /analyze | file=%s | material=%s | grid=%s | session=%s",
        audio_file.filename, material.value, grid_location.value, session_id,
    )

    # ── Validate content type ─────────────────────────────────────────────
    if audio_file.content_type and "wav" not in audio_file.content_type.lower():
        # Warn but do not reject – some browsers send 'audio/x-wav'
        logger.warning(
            "Non-standard content type: %s — proceeding anyway.",
            audio_file.content_type,
        )

    # ── Read file bytes ───────────────────────────────────────────────────
    try:
        file_bytes = await audio_file.read()
    except Exception as exc:
        logger.error("Failed to read upload: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not read the uploaded file.",
        ) from exc

    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    # ── Run analysis pipeline ─────────────────────────────────────────────
    try:
        result = await svc.analyze(
            file_bytes=file_bytes,
            original_filename=audio_file.filename or "upload.wav",
            material=material.value,
            grid_location=grid_location.value,
            session_id=session_id,
        )
    except ValueError as exc:
        # Expected errors: bad audio, too short, wrong format
        logger.warning("Analysis validation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        # Unexpected pipeline failure
        logger.error("Analysis pipeline error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis pipeline failed. See server logs.",
        ) from exc

    return result
