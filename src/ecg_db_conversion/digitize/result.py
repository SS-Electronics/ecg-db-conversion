"""Result types returned by the digitization pipeline.

These mirror the Praanyx portal's ``paper_ecg_ingest`` result contract so the
Parquet + preview + provenance this service emits are drop-in compatible with the
portal's existing ingest. Plain dataclasses -> trivially JSON-serialisable.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

import numpy as np


@dataclass
class GridCalibration:
    """Physical scale recovered (or assumed) for the ECG grid.

    A standard ECG is printed at 25 mm/s sweep, 10 mm/mV gain on a 1 mm grid.
    ``detected`` is False when auto-detection failed and caller-supplied defaults
    were used instead, which downstream MUST surface so a reviewer can override.
    """

    mm_per_s: float
    mm_per_mV: float
    px_per_mm: float
    detected: bool
    sampling_rate_hz: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LeadSignal:
    """One digitized lead: a 1-D millivolt trace plus its quality."""

    lead: str
    samples_mV: np.ndarray
    confidence: float
    bbox: Optional[tuple[int, int, int, int]] = None

    def to_dict(self) -> dict:
        return {
            "lead": self.lead,
            "samples_mV": [round(float(v), 5) for v in self.samples_mV.tolist()],
            "confidence": round(float(self.confidence), 4),
            "bbox": list(self.bbox) if self.bbox is not None else None,
            "n_samples": int(self.samples_mV.shape[0]),
        }


@dataclass
class DigitizationResult:
    """Everything recovered from one ECG image (one page)."""

    leads: list[LeadSignal]
    calibration: GridCalibration
    layout: str
    backend: str
    backend_version: str
    image_path: str
    metadata_text: Optional[str] = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def per_lead_confidence(self) -> dict[str, float]:
        return {ls.lead: round(float(ls.confidence), 4) for ls in self.leads}

    @property
    def mean_confidence(self) -> float:
        if not self.leads:
            return 0.0
        return float(np.mean([ls.confidence for ls in self.leads]))

    def low_confidence_leads(self, threshold: float) -> list[str]:
        return [ls.lead for ls in self.leads if ls.confidence < threshold]

    def to_dict(self, include_samples: bool = True) -> dict:
        leads = [
            ls.to_dict()
            if include_samples
            else {
                "lead": ls.lead,
                "confidence": round(float(ls.confidence), 4),
                "bbox": list(ls.bbox) if ls.bbox is not None else None,
                "n_samples": int(ls.samples_mV.shape[0]),
            }
            for ls in self.leads
        ]
        return {
            "leads": leads,
            "calibration": self.calibration.to_dict(),
            "layout": self.layout,
            "backend": self.backend,
            "backend_version": self.backend_version,
            "image_path": self.image_path,
            "metadata_text": self.metadata_text,
            "per_lead_confidence": self.per_lead_confidence,
            "mean_confidence": round(self.mean_confidence, 4),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }
