"""
EchoScan Edge – Pydantic Response Models
All outbound data contracts are defined here.
These ensure the API surface is stable and self-documenting via OpenAPI.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ─── Sub-models ──────────────────────────────────────────────────────────────

class HealthStatus(str, Enum):
    HEALTHY  = "Healthy"
    DEFECT   = "Possible Defect"
    WARNING  = "Warning"


class RiskLevel(str, Enum):
    LOW      = "Low"
    MODERATE = "Moderate"
    HIGH     = "High"


class AudioMetadata(BaseModel):
    """Metadata about the processed audio signal."""
    original_sample_rate: int  = Field(..., description="Sample rate of the uploaded file (Hz)")
    processed_sample_rate: int = Field(..., description="Sample rate after resampling (Hz)")
    duration_seconds: float    = Field(..., description="Duration of the trimmed audio (s)")
    num_channels_original: int = Field(..., description="Number of channels before mono conversion")
    num_samples: int           = Field(..., description="Number of samples after preprocessing")


class FeatureSummary(BaseModel):
    """
    Compact summary of extracted acoustic features returned to the client.
    Full feature tensors are consumed internally by the ML model.
    """
    # Waveform
    rms_energy: float          = Field(..., description="Root mean square energy")
    zero_crossing_rate: float  = Field(..., description="Mean zero-crossing rate")
    peak_amplitude: float      = Field(..., description="Peak absolute amplitude")

    # FFT
    dominant_frequency_hz: float = Field(..., description="Dominant frequency component (Hz)")
    spectral_centroid_hz: float  = Field(..., description="Spectral centroid (Hz)")
    spectral_bandwidth_hz: float = Field(..., description="Spectral bandwidth (Hz)")

    # MFCC
    mfcc_mean: List[float]     = Field(..., description="Mean of each MFCC coefficient")
    mfcc_std: List[float]      = Field(..., description="Std dev of each MFCC coefficient")

    # Mel Spectrogram
    mel_mean: float            = Field(..., description="Mean of log-Mel spectrogram")
    mel_std: float             = Field(..., description="Std dev of log-Mel spectrogram")


# ─── Primary Response Models ──────────────────────────────────────────────────

class AnalysisResponse(BaseModel):
    """
    Response for POST /analyze.
    This is the primary AI prediction result returned to the frontend.
    """
    # Core prediction fields (matches frontend contract)
    status: HealthStatus       = Field(..., description="AI-predicted structural status")
    confidence: float          = Field(..., ge=0.0, le=100.0, description="Prediction confidence (%)")
    risk: RiskLevel            = Field(..., description="Assessed risk level")
    selected_grid: str         = Field(..., description="Grid location analysed", alias="selectedGrid")

    # Session context
    session_id: str            = Field(..., description="Inspection session ID")
    material: str              = Field(..., description="Material type analysed")
    timestamp: datetime        = Field(default_factory=datetime.utcnow)

    # Diagnostic details
    audio_metadata: AudioMetadata  = Field(..., description="Processed audio properties")
    features: FeatureSummary       = Field(..., description="Extracted acoustic features")
    model_backend: str             = Field(..., description="Model used: 'mock' or 'tensorflow'")

    model_config = {"populate_by_name": True}


class InspectionSession(BaseModel):
    """Response for POST /start-inspection."""
    session_id: str            = Field(..., description="UUID for this inspection session")
    material: str              = Field(..., description="Material type")
    grid_location: str         = Field(..., description="Selected grid cell")
    status: str                = Field(default="ready", description="Session state")
    created_at: datetime       = Field(default_factory=datetime.utcnow)
    inspector_id: Optional[str] = None
    notes: Optional[str]       = None


class HealthResponse(BaseModel):
    """Response for GET /health."""
    status: str                = Field(default="ok")
    app_name: str
    version: str
    model_backend: str
    timestamp: datetime        = Field(default_factory=datetime.utcnow)
    details: Dict[str, Any]    = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Standardised error envelope."""
    error: str
    detail: Optional[str] = None
    timestamp: datetime   = Field(default_factory=datetime.utcnow)
