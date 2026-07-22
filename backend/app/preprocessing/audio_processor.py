"""
EchoScan Edge – Audio Preprocessor
Pipeline: Mono → Resample → Normalize → Trim Silence

All steps are stateless functions wrapped inside AudioProcessor.
The processor is dependency-injected via FastAPI's Depends() mechanism.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

import librosa
import numpy as np
import soundfile as sf

from app.config import Settings
from app.utils.logger import logger


@dataclass
class ProcessedAudio:
    """
    Container for all data produced by the preprocessing pipeline.
    Passed downstream to the feature extractor.
    """
    waveform: np.ndarray        # Float32 mono waveform, shape (N,)
    sample_rate: int            # Target sample rate (e.g. 16 000 Hz)
    duration: float             # Duration in seconds after trimming
    original_sample_rate: int   # Sample rate of the source file
    original_channels: int      # Channel count before mono conversion
    num_samples: int            # Length of the trimmed waveform


class AudioProcessor:
    """
    Stateless audio preprocessing service.
    Accepts a path to a WAV file and returns a ProcessedAudio object.
    """

    def __init__(self, settings: Settings):
        self.target_sr = settings.TARGET_SAMPLE_RATE
        self.top_db    = settings.TOP_DB

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    def process(self, file_path: Path) -> ProcessedAudio:
        """
        Execute the full preprocessing pipeline on a WAV file.

        Steps:
          1. Load audio (preserves native sample rate and channels)
          2. Convert to mono
          3. Resample to target_sr
          4. Normalize amplitude to [-1, 1]
          5. Trim leading/trailing silence

        Returns:
            ProcessedAudio dataclass ready for feature extraction.

        Raises:
            ValueError: If the file cannot be read or is too short after trimming.
        """
        logger.info("Preprocessing: %s", file_path.name)

        # Step 1 – Load (native sr, native channels)
        waveform, native_sr = self._load(file_path)
        original_channels   = self._get_channel_count(file_path)
        original_sr         = native_sr

        logger.debug("  Loaded  | sr=%d Hz | channels=%d | samples=%d",
                     native_sr, original_channels, waveform.shape[-1])

        # Step 2 – Mono
        waveform = self._to_mono(waveform)
        logger.debug("  Mono    | samples=%d", waveform.shape[0])

        # Step 3 – Resample
        waveform = self._resample(waveform, native_sr)
        logger.debug("  Resamp  | sr=%d Hz | samples=%d", self.target_sr, waveform.shape[0])

        # Step 4 – Normalize
        waveform = self._normalize(waveform)
        logger.debug("  Norm    | peak=%.4f", float(np.abs(waveform).max()))

        # Step 5 – Trim silence
        waveform = self._trim_silence(waveform)
        logger.debug("  Trim    | samples=%d", waveform.shape[0])

        # Sanity check – must have some signal left
        min_samples = int(self.target_sr * 0.05)   # at least 50 ms
        if waveform.shape[0] < min_samples:
            raise ValueError(
                "Audio is too short after trimming silence "
                f"({waveform.shape[0]} samples). "
                "Please record for at least 0.5 seconds."
            )

        duration = waveform.shape[0] / self.target_sr
        logger.info("Preprocessing complete | duration=%.3fs", duration)

        return ProcessedAudio(
            waveform=waveform.astype(np.float32),
            sample_rate=self.target_sr,
            duration=duration,
            original_sample_rate=original_sr,
            original_channels=original_channels,
            num_samples=waveform.shape[0],
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Private Steps
    # ─────────────────────────────────────────────────────────────────────────

    def _load(self, file_path: Path) -> Tuple[np.ndarray, int]:
        """
        Load audio with librosa at native sample rate.
        mono=False preserves the original channel layout.
        """
        try:
            waveform, sr = librosa.load(str(file_path), sr=None, mono=False)
        except Exception as exc:
            raise ValueError(f"Could not load audio file: {exc}") from exc
        return waveform, int(sr)

    def _get_channel_count(self, file_path: Path) -> int:
        """Read the native channel count using soundfile (fast, metadata only)."""
        try:
            info = sf.info(str(file_path))
            return info.channels
        except Exception:
            return 1  # safe default

    def _to_mono(self, waveform: np.ndarray) -> np.ndarray:
        """
        Convert multi-channel audio to mono by averaging channels.
        If already 1-D (mono), return as-is.
        """
        if waveform.ndim == 1:
            return waveform
        # librosa loads multichannel as (channels, samples)
        return np.mean(waveform, axis=0)

    def _resample(self, waveform: np.ndarray, native_sr: int) -> np.ndarray:
        """
        Resample to target_sr using librosa's high-quality resampler.
        No-op if already at target rate.
        """
        if native_sr == self.target_sr:
            return waveform
        return librosa.resample(waveform, orig_sr=native_sr, target_sr=self.target_sr)

    def _normalize(self, waveform: np.ndarray) -> np.ndarray:
        """
        Peak normalization: scale so the maximum absolute value is 1.0.
        Returns the original array if it's silent (avoids division by zero).
        """
        peak = np.abs(waveform).max()
        if peak < 1e-9:
            logger.warning("Audio appears to be silent (peak amplitude ≈ 0).")
            return waveform
        return waveform / peak

    def _trim_silence(self, waveform: np.ndarray) -> np.ndarray:
        """
        Trim leading and trailing silence below top_db threshold.
        Returns the trimmed waveform (or original if trimming fails).
        """
        trimmed, _ = librosa.effects.trim(waveform, top_db=self.top_db)
        return trimmed
