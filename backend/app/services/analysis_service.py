"""
EchoScan Edge – Analysis Service
Orchestrates the complete audio analysis pipeline:

  1. Save uploaded file (FileUtils)
  2. Preprocess audio (AudioProcessor)
  3. Extract features (FeatureExtractor)
  4. Run AI prediction (Predictor)
  5. Assemble and return AnalysisResponse

All dependencies are injected; this service has no direct knowledge of
HTTP or file I/O beyond what FileUtils provides.
"""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import Settings
from app.feature_extraction.feature_extractor import FeatureExtractor
from app.ml.predictor import Predictor
from app.models.response_models import (
    AnalysisResponse,
    AudioMetadata,
    FeatureSummary,
    HealthStatus,
    RiskLevel,
)
from app.preprocessing.audio_processor import AudioProcessor
from app.utils.file_utils import FileUtils
from app.utils.logger import logger


class AnalysisService:
    """
    Top-level pipeline coordinator.
    Injected as a singleton via FastAPI's dependency system.
    """

    def __init__(
        self,
        settings: Settings,
        file_utils: FileUtils,
        audio_processor: AudioProcessor,
        feature_extractor: FeatureExtractor,
        predictor: Predictor,
    ):
        self.settings          = settings
        self.file_utils        = file_utils
        self.audio_processor   = audio_processor
        self.feature_extractor = feature_extractor
        self.predictor         = predictor

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    async def analyze(
        self,
        file_bytes: bytes,
        original_filename: str,
        material: str,
        grid_location: str,
        session_id: Optional[str] = None,
    ) -> AnalysisResponse:
        """
        Execute the full analysis pipeline for a single WAV upload.

        Args:
            file_bytes:        Raw bytes of the uploaded WAV file.
            original_filename: Original client filename (used for validation).
            material:          Material type string (e.g. "carbon-fiber").
            grid_location:     Grid cell string (e.g. "B2").
            session_id:        Optional session UUID from /start-inspection.

        Returns:
            AnalysisResponse ready to serialise as JSON.

        Raises:
            ValueError: Propagated from preprocessing / file utils on bad input.
        """
        sid = session_id or str(uuid.uuid4())
        logger.info(
            "Analysis started | session=%s | material=%s | grid=%s",
            sid, material, grid_location,
        )

        temp_path: Optional[Path] = None
        try:
            # ── Step 1: Persist upload ─────────────────────────────────────
            temp_path = await self.file_utils.save_upload(file_bytes, original_filename)

            # ── Step 2: Preprocess audio ───────────────────────────────────
            processed = self.audio_processor.process(temp_path)

            # ── Step 3: Extract features ───────────────────────────────────
            extracted = self.feature_extractor.extract(processed)

            # ── Step 4: Run prediction ─────────────────────────────────────
            prediction = self.predictor.predict(
                features=extracted.raw,
                material=material,
                grid_location=grid_location,
            )

            # ── Step 5: Assemble response ──────────────────────────────────
            response = self._build_response(
                session_id=sid,
                material=material,
                grid_location=grid_location,
                processed=processed,
                features_summary=extracted.summary,
                prediction=prediction,
            )

            logger.info(
                "Analysis complete | session=%s | status=%s | confidence=%.1f%%",
                sid, prediction.status, prediction.confidence,
            )
            return response

        finally:
            # Always clean up the temp file, even on failure
            if temp_path:
                self.file_utils.cleanup(temp_path)

    # ─────────────────────────────────────────────────────────────────────────
    # Private helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _build_response(
        self,
        session_id: str,
        material: str,
        grid_location: str,
        processed,
        features_summary: dict,
        prediction,
    ) -> AnalysisResponse:
        """Map pipeline outputs to the AnalysisResponse Pydantic model."""

        audio_meta = AudioMetadata(
            original_sample_rate=processed.original_sample_rate,
            processed_sample_rate=processed.sample_rate,
            duration_seconds=round(processed.duration, 3),
            num_channels_original=processed.original_channels,
            num_samples=processed.num_samples,
        )

        feat_summary = FeatureSummary(
            rms_energy=features_summary["rms_energy"],
            zero_crossing_rate=features_summary["zero_crossing_rate"],
            peak_amplitude=features_summary["peak_amplitude"],
            dominant_frequency_hz=features_summary["dominant_frequency_hz"],
            spectral_centroid_hz=features_summary["spectral_centroid_hz"],
            spectral_bandwidth_hz=features_summary["spectral_bandwidth_hz"],
            mfcc_mean=features_summary["mfcc_mean"],
            mfcc_std=features_summary["mfcc_std"],
            mel_mean=features_summary["mel_mean"],
            mel_std=features_summary["mel_std"],
        )

        return AnalysisResponse(
            status=HealthStatus(prediction.status),
            confidence=prediction.confidence,
            risk=RiskLevel(prediction.risk),
            selectedGrid=grid_location,
            session_id=session_id,
            material=material,
            timestamp=datetime.utcnow(),
            audio_metadata=audio_meta,
            features=feat_summary,
            model_backend=prediction.model_backend,
        )
