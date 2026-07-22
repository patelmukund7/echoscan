"""
EchoScan Edge – Feature Extractor
Converts a preprocessed waveform into a rich set of acoustic features:

  • Waveform stats   – RMS energy, zero-crossing rate, peak amplitude
  • FFT              – dominant frequency, spectral centroid, spectral bandwidth
  • Mel Spectrogram  – log-mel mean and std (global)
  • MFCC             – per-coefficient mean and std (13 coefficients)

The full feature dict is consumed by the ML predictor.
A compact FeatureSummary (Pydantic model) is returned to the API client.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any

import librosa
import numpy as np

from app.config import Settings
from app.preprocessing.audio_processor import ProcessedAudio
from app.utils.logger import logger


@dataclass
class ExtractedFeatures:
    """
    Full feature set produced by the extractor.
    'raw' contains numpy arrays used by the ML model.
    'summary' contains scalar/list values safe for JSON serialisation.
    """
    raw: Dict[str, Any] = field(default_factory=dict)
    summary: Dict[str, Any] = field(default_factory=dict)


class FeatureExtractor:
    """
    Stateless acoustic feature extractor.
    Injected into AnalysisService via FastAPI's dependency system.
    """

    def __init__(self, settings: Settings):
        self.sr          = settings.TARGET_SAMPLE_RATE
        self.n_mfcc      = settings.N_MFCC
        self.n_fft       = settings.N_FFT
        self.hop_length  = settings.HOP_LENGTH
        self.n_mels      = settings.N_MELS

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    def extract(self, audio: ProcessedAudio) -> ExtractedFeatures:
        """
        Run the full feature extraction pipeline on a ProcessedAudio object.

        Returns:
            ExtractedFeatures with both raw arrays (for the model)
            and a JSON-serialisable summary (for the API response).
        """
        logger.info("Feature extraction started | duration=%.3fs", audio.duration)

        y  = audio.waveform
        sr = audio.sample_rate

        # 1 – Waveform statistics
        waveform_feats = self._waveform_stats(y, sr)

        # 2 – FFT / frequency domain
        fft_feats = self._fft_features(y, sr)

        # 3 – Mel Spectrogram
        mel_feats, mel_raw = self._mel_spectrogram(y, sr)

        # 4 – MFCC
        mfcc_feats, mfcc_raw = self._mfcc(y, sr)

        # ── Assemble raw feature dict for the model ──────────────────────────
        raw = {
            "waveform"        : y,
            "mfcc"            : mfcc_raw,             # shape (n_mfcc, T)
            "mel_spectrogram" : mel_raw,               # shape (n_mels, T)
            "fft_magnitude"   : fft_feats["fft_magnitude"],
            "fft_freqs"       : fft_feats["fft_freqs"],
            **{k: v for k, v in waveform_feats.items()},
            **{k: v for k, v in fft_feats.items()
               if k not in ("fft_magnitude", "fft_freqs")},
            **{k: v for k, v in mel_feats.items()},
            **{k: v for k, v in mfcc_feats.items()},
        }

        # ── Assemble JSON-safe summary ───────────────────────────────────────
        summary = {
            # Waveform
            "rms_energy"           : float(waveform_feats["rms_energy"]),
            "zero_crossing_rate"   : float(waveform_feats["zero_crossing_rate"]),
            "peak_amplitude"       : float(waveform_feats["peak_amplitude"]),
            # FFT
            "dominant_frequency_hz": float(fft_feats["dominant_frequency_hz"]),
            "spectral_centroid_hz" : float(fft_feats["spectral_centroid_hz"]),
            "spectral_bandwidth_hz": float(fft_feats["spectral_bandwidth_hz"]),
            # MFCC
            "mfcc_mean"            : mfcc_feats["mfcc_mean"].tolist(),
            "mfcc_std"             : mfcc_feats["mfcc_std"].tolist(),
            # Mel
            "mel_mean"             : float(mel_feats["mel_mean"]),
            "mel_std"              : float(mel_feats["mel_std"]),
        }

        logger.info(
            "Feature extraction done | dominant_freq=%.1f Hz | rms=%.4f",
            summary["dominant_frequency_hz"],
            summary["rms_energy"],
        )
        return ExtractedFeatures(raw=raw, summary=summary)

    # ─────────────────────────────────────────────────────────────────────────
    # Private Extractors
    # ─────────────────────────────────────────────────────────────────────────

    def _waveform_stats(self, y: np.ndarray, sr: int) -> Dict[str, Any]:
        """
        Compute time-domain statistics from the raw waveform.
        """
        rms   = float(np.sqrt(np.mean(y ** 2)))
        zcr   = float(np.mean(librosa.feature.zero_crossing_rate(y)))
        peak  = float(np.abs(y).max())
        return {
            "rms_energy"         : rms,
            "zero_crossing_rate" : zcr,
            "peak_amplitude"     : peak,
        }

    def _fft_features(self, y: np.ndarray, sr: int) -> Dict[str, Any]:
        """
        Compute FFT-based frequency domain features.

        - fft_magnitude    : one-sided magnitude spectrum
        - fft_freqs        : corresponding frequency bins (Hz)
        - dominant_frequency_hz: frequency with highest magnitude
        - spectral_centroid_hz : centre of mass of the spectrum
        - spectral_bandwidth_hz: spread around the centroid
        """
        # One-sided FFT
        fft_complex  = np.fft.rfft(y, n=self.n_fft)
        fft_magnitude = np.abs(fft_complex)
        fft_freqs    = np.fft.rfftfreq(self.n_fft, d=1.0 / sr)

        dominant_freq = float(fft_freqs[np.argmax(fft_magnitude)])

        # Spectral centroid and bandwidth via librosa (frame-based, averaged)
        centroid  = librosa.feature.spectral_centroid(
            y=y, sr=sr, n_fft=self.n_fft, hop_length=self.hop_length
        )
        bandwidth = librosa.feature.spectral_bandwidth(
            y=y, sr=sr, n_fft=self.n_fft, hop_length=self.hop_length
        )

        return {
            "fft_magnitude"      : fft_magnitude,
            "fft_freqs"          : fft_freqs,
            "dominant_frequency_hz": dominant_freq,
            "spectral_centroid_hz" : float(np.mean(centroid)),
            "spectral_bandwidth_hz": float(np.mean(bandwidth)),
        }

    def _mel_spectrogram(
        self, y: np.ndarray, sr: int
    ) -> tuple[Dict[str, Any], np.ndarray]:
        """
        Compute the log-power Mel spectrogram and return global statistics
        alongside the raw 2D array for the model.
        """
        mel = librosa.feature.melspectrogram(
            y=y,
            sr=sr,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_mels=self.n_mels,
        )
        log_mel = librosa.power_to_db(mel, ref=np.max)
        stats = {
            "mel_mean": float(np.mean(log_mel)),
            "mel_std" : float(np.std(log_mel)),
        }
        return stats, log_mel

    def _mfcc(
        self, y: np.ndarray, sr: int
    ) -> tuple[Dict[str, Any], np.ndarray]:
        """
        Compute n_mfcc Mel-frequency cepstral coefficients.
        Returns per-coefficient mean and std vectors, plus the raw 2D array.
        """
        mfcc = librosa.feature.mfcc(
            y=y,
            sr=sr,
            n_mfcc=self.n_mfcc,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
        )
        stats = {
            "mfcc_mean": np.mean(mfcc, axis=1),   # shape (n_mfcc,)
            "mfcc_std" : np.std(mfcc,  axis=1),   # shape (n_mfcc,)
        }
        return stats, mfcc
