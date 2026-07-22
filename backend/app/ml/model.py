"""
EchoScan Edge – TensorFlow Model (Stub)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
This file is the drop-in replacement for mock_model.py once a real
TensorFlow/Keras model has been trained.

HOW TO ACTIVATE
  1. Train the model (see training notes below).
  2. Save it:
       model.save("app/ml/saved_model/")
  3. Set  MODEL_BACKEND=tensorflow  in  .env
  4. Restart the server.  No other changes required.

TRAINING NOTES
  • Input features recommended:
      - MFCC matrix        (13 × T)
      - Mel spectrogram    (128 × T)
      - Flattened scalar features: [rms, zcr, dom_freq, mel_std, ...]
  • Output: softmax over 3 classes  [Healthy, Warning, Possible Defect]
  • Suggested architecture:
      CNN (2D) on mel spectrogram → flatten → Dense → softmax
      or
      LSTM on MFCC time-steps → Dense → softmax
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Any

import numpy as np

from app.ml.mock_model import PredictionResult
from app.utils.logger import logger

# Lazy import – TensorFlow is only imported if this backend is active
# so the app boots without TF installed when using the mock.
_tf = None
_keras_model = None


def _load_tensorflow() -> None:
    """Import TensorFlow and load the SavedModel (called once at startup)."""
    global _tf, _keras_model
    try:
        import tensorflow as tf
        _tf = tf
        logger.info("TensorFlow %s loaded.", tf.__version__)
    except ImportError as exc:
        raise RuntimeError(
            "TensorFlow is not installed.  "
            "Run:  pip install tensorflow  or switch MODEL_BACKEND=mock"
        ) from exc


def load_model(model_path: Path) -> None:
    """
    Load a SavedModel from disk.  Called once during application startup
    (FastAPI lifespan) to avoid cold-start latency on the first request.
    """
    global _keras_model
    _load_tensorflow()
    if not model_path.exists():
        raise FileNotFoundError(
            f"TensorFlow SavedModel not found at: {model_path}\n"
            "Train and save the model first, or use MODEL_BACKEND=mock."
        )
    _keras_model = _tf.keras.models.load_model(str(model_path))
    logger.info("TensorFlow model loaded from %s", model_path)


class TensorFlowClassifier:
    """
    Production classifier backed by a trained Keras model.
    Implements the same interface as MockClassifier.
    """

    MODEL_BACKEND = "tensorflow"

    # Class labels must match the training label encoding
    CLASSES = ["Healthy", "Warning", "Possible Defect"]
    RISKS   = ["Low",     "Moderate", "High"]

    def predict(
        self,
        features: Dict[str, Any],
        material: str,
        grid_location: str,
    ) -> PredictionResult:
        """
        Run inference using the loaded Keras model.

        Raises:
            RuntimeError: If the model has not been loaded yet.
        """
        if _keras_model is None:
            raise RuntimeError(
                "TensorFlow model is not loaded.  "
                "Ensure MODEL_BACKEND=tensorflow and the model file exists."
            )

        # ── Build input tensor ────────────────────────────────────────────
        input_tensor = self._build_input(features)

        # ── Inference ─────────────────────────────────────────────────────
        probabilities = _keras_model.predict(input_tensor, verbose=0)[0]

        # ── Decode output ─────────────────────────────────────────────────
        class_idx  = int(np.argmax(probabilities))
        confidence = float(probabilities[class_idx]) * 100.0
        status     = self.CLASSES[class_idx]
        risk       = self.RISKS[class_idx]

        logger.debug(
            "TFClassifier | status=%s | confidence=%.1f%% | probs=%s",
            status, confidence, probabilities.tolist(),
        )

        return PredictionResult(
            status=status,
            confidence=round(confidence, 1),
            risk=risk,
            model_backend=self.MODEL_BACKEND,
            raw_scores={cls: round(float(p), 4) for cls, p in
                        zip(self.CLASSES, probabilities)},
        )

    def _build_input(self, features: Dict[str, Any]) -> "np.ndarray":
        """
        Construct the model input tensor from the feature dictionary.

        ── IMPORTANT ──────────────────────────────────────────────────────
        The feature vector format here MUST match what was used during
        training.  Adjust the feature list to match your training pipeline.
        ────────────────────────────────────────────────────────────────────
        """
        mfcc_mean = np.array(features.get("mfcc_mean", np.zeros(13)), dtype=np.float32)
        mfcc_std  = np.array(features.get("mfcc_std",  np.zeros(13)), dtype=np.float32)

        scalar_feats = np.array([
            features.get("rms_energy",            0.0),
            features.get("zero_crossing_rate",    0.0),
            features.get("dominant_frequency_hz", 0.0),
            features.get("spectral_centroid_hz",  0.0),
            features.get("spectral_bandwidth_hz", 0.0),
            features.get("mel_mean",              0.0),
            features.get("mel_std",               0.0),
        ], dtype=np.float32)

        # Concatenate into a flat feature vector: (13 + 13 + 7,) = (33,)
        feature_vector = np.concatenate([mfcc_mean, mfcc_std, scalar_feats])

        # Add batch dimension: (1, 33)
        return feature_vector[np.newaxis, :]
