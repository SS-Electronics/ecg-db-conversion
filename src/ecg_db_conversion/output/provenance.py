"""Build the provenance record stamped alongside each digitized signal.

Provenance is what makes a paper-derived record auditable: which backend, which
version, what calibration, which leads fell below the auto-accept gate (and so
require a human), and the original file it came from.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..digitize.ocr import parse_metadata
from ..digitize.result import DigitizationResult


def build_provenance(
    result: DigitizationResult,
    *,
    autoaccept_confidence: float,
    original_filename: str | None = None,
    page_index: int | None = None,
) -> dict:
    """Assemble the provenance dict for one digitized page."""
    low = result.low_confidence_leads(autoaccept_confidence)
    return {
        "source": "paper-ecg",
        "digitized_at": datetime.now(timezone.utc).isoformat(),
        "backend": result.backend,
        "backend_version": result.backend_version,
        "layout": result.layout,
        "calibration": result.calibration.to_dict(),
        "original_filename": original_filename,
        "page_index": page_index,
        "image_path": result.image_path,
        "per_lead_confidence": result.per_lead_confidence,
        "mean_confidence": round(result.mean_confidence, 4),
        "autoaccept_confidence": autoaccept_confidence,
        "auto_accepted": not low,
        "low_confidence_leads": low,
        "metadata_text": result.metadata_text,
        "metadata_fields": parse_metadata(result.metadata_text),
        "errors": list(result.errors),
        "warnings": list(result.warnings),
    }


def write_provenance(
    result: DigitizationResult,
    provenance_out: str | Path,
    *,
    autoaccept_confidence: float,
    original_filename: str | None = None,
    page_index: int | None = None,
) -> dict:
    provenance_out = Path(provenance_out)
    provenance_out.parent.mkdir(parents=True, exist_ok=True)
    prov = build_provenance(
        result,
        autoaccept_confidence=autoaccept_confidence,
        original_filename=original_filename,
        page_index=page_index,
    )
    with open(provenance_out, "w") as fh:
        json.dump(prov, fh, indent=2)
    return prov
