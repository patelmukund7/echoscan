"""
EchoScan Edge – Predictor (Dependency-Injected Router)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
This module is the single entry point for the ML prediction stage.
It reads MODEL_BACKEND from config and routes to the correct classifier.

  MODEL_BACKEND = "mock"        → MockClassifier      (Phase 1 MVP)
  MODEL_BACKEND = "tensorflow"  → TensorFlowClassifier (Phase 2)

Nothing else in the codebase knows which model is active.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from typing import Dict, Any, Protocol, runtime_checkable

from app.config import Settings
from app.ml.mock_model import MockClassifier, PredictionResult
from app.utils.logger import logger


# ─── Classifier Protocol (structural typing) ─────────────────────────────────

@runtime_checkable
class ClassifierProtocol(Protocol):
    """
    Any class implementing this protocol can be used as a classifier.
    This decouples the service layer from any specific model implementation.
    """
    MODEL_BACKEND: str

    def predict(
        self,
        features: Dict[str, Any],
        material: str,
        grid_location: str,
    ) -> PredictionResult:
        ...


# ─── Predictor ───────────────────────────────────────────────────────────────

class Predictor:
    """
    Unified predictor that wraps whichever classifier backend is configured.
    Instantiated once at application startup and injected into services.
    """

    def __init__(self, settings: Settings):
        self._classifier: ClassifierProtocol = self._load_classifier(settings)
        logger.info(
            "Predictor initialised | backend=%s",
            self._classifier.MODEL_BACKEND,
        )

    @property
    def backend_name(self) -> str:
        return self._classifier.MODEL_BACKEND

    def predict(
        self,
        features: Dict[str, Any],
        material: str,
        grid_location: str,
    ) -> PredictionResult:
        """
        Delegate to the active classifier backend.

        Args:
            features:      Raw feature dict from FeatureExtractor.
            material:      Material type string.
            grid_location: Grid cell string (e.g. "B2").

        Returns:
            PredictionResult dataclass.
        """
        logger.info(
            "Running prediction | backend=%s | material=%s | grid=%s",
            self.backend_name, material, grid_location,
        )
        return self._classifier.predict(features, material, grid_location)

    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _load_classifier(settings: Settings) -> ClassifierProtocol:
        """
        Instantiate the correct classifier based on MODEL_BACKEND setting.
        """
        backend = settings.MODEL_BACKEND.lower().strip()

        if backend == "mock":
            logger.info("Loading MockClassifier (signal-aware heuristic model)")
            return MockClassifier()

        elif backend == "tensorflow":
            # Lazy import – only bring in TF dependencies if explicitly requested
            from app.ml.model import TensorFlowClassifier, load_model
            logger.info("Loading TensorFlowClassifier from %s", settings.TF_MODEL_PATH)
            load_model(settings.TF_MODEL_PATH)
            return TensorFlowClassifier()

        else:
            raise ValueError(
                f"Unknown MODEL_BACKEND '{backend}'. "
                "Valid values: 'mock', 'tensorflow'."
            )
