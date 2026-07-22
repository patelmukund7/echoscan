"""
EchoScan Edge – Pydantic Request Models
All inbound data contracts are defined here.
FastAPI validates these automatically on each request.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class MaterialType(str, Enum):
    """Supported material types for acoustic profiling."""
    CARBON_FIBER    = "carbon-fiber"
    FIBERGLASS      = "fiberglass"
    COMPOSITE_PANEL = "composite-panel"
    ACRYLIC         = "acrylic"
    WOOD            = "wood"


class GridLocation(str, Enum):
    """
    Valid 3×3 grid locations.
    Row: A–C  |  Column: 1–3
    """
    A1 = "A1"; A2 = "A2"; A3 = "A3"
    B1 = "B1"; B2 = "B2"; B3 = "B3"
    C1 = "C1"; C2 = "C2"; C3 = "C3"


class StartInspectionRequest(BaseModel):
    """
    Body for POST /start-inspection.
    Creates a new inspection session before audio is captured.
    """
    material: MaterialType = Field(
        ...,
        description="Material being inspected.",
        examples=["carbon-fiber"],
    )
    grid_location: GridLocation = Field(
        ...,
        description="Selected 3×3 grid cell.",
        examples=["B2"],
    )
    inspector_id: Optional[str] = Field(
        default=None,
        description="Optional operator identifier for traceability.",
        max_length=64,
    )
    notes: Optional[str] = Field(
        default=None,
        description="Free-text pre-inspection notes.",
        max_length=500,
    )
