"""
EchoScan Edge – Mock Classifier
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PURPOSE
  Simulates the AI prediction stage during Phase 1 (no trained model).
  Uses *real* extracted acoustic features to produce a signal-aware
  result rather than pure randomness, so demo predictions are
  plausible and correlated with the actual tap sound.

REPLACEMENT
  When a trained TensorFlow model is available:
    1. Train and save model to  app/ml/saved_model/
    2. Implement the same interface in  app/ml/model.py
    3. Change  MODEL_BACKEND=tensorflow  in .env
  The predictor.py router handles this swap — no API changes needed.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from dataclasses import dataclass
from typing import Dict, Any

import numpy as np

from app.utils.logger import logger


# ─────────────────────────────────────────────────────────────────────────────
# Material acoustic profiles
# Each material has a characteristic "healthy" frequency range and expected
# RMS energy envelope.  Deviations from these baselines raise the defect score.
# ─────────────────────────────────────────────────────────────────────────────
MATERIAL_PROFILES: Dict[str, Dict[str, Any]] = {
    "carbon-fiber": {
        "healthy_freq_range": (800, 3500),    # Hz
        "healthy_rms_range" : (0.05, 0.55),
        "defect_sensitivity": 0.65,           # How sensitive to anomalies (0–1)
    },
    "fiberglass": {
        "healthy_freq_range": (600, 3000),
        "healthy_rms_range" : (0.04, 0.50),
        "defect_sensitivity": 0.60,
    },
    "composite-panel": {
        "healthy_freq_range": (500, 2800),
        "healthy_rms_range" : (0.04, 0.52),
        "defect_sensitivity": 0.70,
    },
    "acrylic": {
        "healthy_freq_range": (400, 2500),
        "healthy_rms_range" : (0.03, 0.45),
        "defect_sensitivity": 0.55,
    },
    "wood": {
        "healthy_freq_range": (200, 1800),
        "healthy_rms_range" : (0.03, 0.45),
        "defect_sensitivity": 0.50,
    },
}

DEFAULT_PROFILE = {
    "healthy_freq_range": (500, 3000),
    "healthy_rms_range" : (0.04, 0.50),
    "defect_sensitivity": 0.60,
}


@dataclass
class PredictionResult:
    """Structured output of the classifier."""
    status: str             # "Healthy" | "Possible Defect" | "Warning"
    confidence: float       # 0.0 – 100.0
    risk: str               # "Low" | "Moderate" | "High"
    model_backend: str      # "mock"
    raw_scores: Dict[str, float]


class MockClassifier:
    """
    Signal-aware mock classifier.

    Algorithm:
      1. Pull key acoustic features from the extracted feature dict.
      2. Compare against the material's expected healthy profile.
      3. Compute an 'anomaly score' (0 = perfect, 1 = highly anomalous).
      4. Map the score to a prediction label + confidence.

    No randomness – given the same audio + material, the result is
    deterministic and physically grounded.
    """

    MODEL_BACKEND = "mock"

    def predict(
        self,
        features: Dict[str, Any],
        material: str,
        grid_location: str,
    ) -> PredictionResult:
        """
        Run the mock classification.

        Args:
            features:      raw feature dict from FeatureExtractor.extract()
            material:      material type string (e.g. "carbon-fiber")
            grid_location: grid cell (e.g. "B2") – unused by mock, included
                           for interface parity with the real model.

        Returns:
            PredictionResult dataclass.
        """
        profile = MATERIAL_PROFILES.get(material, DEFAULT_PROFILE)
        anomaly_score = self._compute_anomaly_score(features, profile)

        logger.debug("MockClassifier | material=%s | anomaly_score=%.4f",
                     material, anomaly_score)

        status, confidence, risk = self._score_to_prediction(anomaly_score)

        return PredictionResult(
            status=status,
            confidence=round(confidence, 1),
            risk=risk,
            model_backend=self.MODEL_BACKEND,
            raw_scores={
                "anomaly_score": round(anomaly_score, 4),
                "healthy_score": round(1.0 - anomaly_score, 4),
            },
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Private helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _compute_anomaly_score(
        self,
        features: Dict[str, Any],
        profile: Dict[str, Any],
    ) -> float:
        """
        Combine multiple acoustic signals into a single anomaly score in [0, 1].

        Scoring sub-components:
          • freq_score  – dominant frequency inside/outside healthy range
          • rms_score   – RMS energy inside/outside expected range
          • zcr_score   – zero-crossing rate (high ZCR → noisy/cracked signal)
          • mel_score   – mel spectrogram std (high spread → anomalous energy)
          • mfcc_score  – MFCC coefficient energy (high MFCC energy → anomaly)
        """
        sensitivity = profile["defect_sensitivity"]

        # ── 1. Dominant frequency ──────────────────────────────────────────
        f_low, f_high = profile["healthy_freq_range"]
        dom_freq = features.get("dominant_frequency_hz", (f_low + f_high) / 2)
        freq_score = self._range_deviation(dom_freq, f_low, f_high)

        # ── 2. RMS energy ─────────────────────────────────────────────────
        rms_low, rms_high = profile["healthy_rms_range"]
        rms = features.get("rms_energy", (rms_low + rms_high) / 2)
        rms_score = self._range_deviation(rms, rms_low, rms_high)

        # ── 3. Zero-crossing rate (high = noisy / cracked) ────────────────
        zcr = features.get("zero_crossing_rate", 0.1)
        # Typical healthy ZCR for tap sounds: < 0.15
        zcr_score = min(zcr / 0.25, 1.0)

        # ── 4. Mel spectrogram std (high spread = anomalous energy spread) ─
        mel_std = features.get("mel_std", 20.0)
        # Healthy tap: mel_std typically 15–30 dB
        mel_score = self._range_deviation(mel_std, 15.0, 35.0) * 0.5

        # ── 5. High MFCC energy (coefficients 6–12) ───────────────────────
        mfcc_mean = features.get("mfcc_mean", np.zeros(13))
        if isinstance(mfcc_mean, np.ndarray) and len(mfcc_mean) >= 7:
            high_mfcc_energy = float(np.abs(mfcc_mean[6:]).mean())
            mfcc_score = min(high_mfcc_energy / 30.0, 1.0)
        else:
            mfcc_score = 0.0

        # ── Weighted average ──────────────────────────────────────────────
        raw_score = (
            0.30 * freq_score +
            0.20 * rms_score  +
            0.20 * zcr_score  +
            0.15 * mel_score  +
            0.15 * mfcc_score
        )

        # Apply material sensitivity scaling
        anomaly = float(np.clip(raw_score * sensitivity, 0.0, 1.0))
        return anomaly

    @staticmethod
    def _range_deviation(value: float, low: float, high: float) -> float:
        """
        Return 0.0 if value is inside [low, high].
        Returns a score in (0, 1] proportional to how far outside the value is.
        """
        if low <= value <= high:
            return 0.0
        if value < low:
            return min((low - value) / (low + 1e-9), 1.0)
        return min((value - high) / (high + 1e-9), 1.0)

    @staticmethod
    def _score_to_prediction(score: float) -> tuple[str, float, str]:
        """
        Map anomaly score to (status, confidence %, risk level).

        Thresholds (tunable):
          0.00 – 0.30  → Healthy      | Low
          0.30 – 0.55  → Warning      | Moderate
          0.55 – 1.00  → Defect       | High
        """
        if score < 0.30:
            status     = "Healthy"
            confidence = 100.0 - (score / 0.30) * 12.0    # 88–100%
            risk       = "Low"
        elif score < 0.55:
            status     = "Warning"
            norm       = (score - 0.30) / 0.25
            confidence = 75.0 + norm * 10.0                 # 75–85%
            risk       = "Moderate"
        else:
            status     = "Possible Defect"
            norm       = (score - 0.55) / 0.45
            confidence = 80.0 + norm * 18.0                 # 80–98%
            risk       = "High"

        return status, float(np.clip(confidence, 0.0, 100.0)), risk
