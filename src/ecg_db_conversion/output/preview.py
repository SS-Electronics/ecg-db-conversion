"""Build the downsampled per-lead preview JSON for the review overlay."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..digitize.result import DigitizationResult


def build_preview(result: DigitizationResult, max_samples: int = 1000) -> dict:
    """Compact per-lead JSON: downsampled mV + confidence + bbox."""
    leads = []
    for ls in result.leads:
        arr = ls.samples_mV
        n = arr.shape[0]
        if n > max_samples:
            idx = np.linspace(0, n - 1, max_samples).astype(int)
            arr = arr[idx]
        leads.append(
            {
                "lead": ls.lead,
                "confidence": round(float(ls.confidence), 4),
                "bbox": list(ls.bbox) if ls.bbox is not None else None,
                "samples_mV": [None if np.isnan(v) else round(float(v), 4) for v in arr.tolist()],
                "n_samples": int(n),
            }
        )
    return {
        "leads": leads,
        "calibration": result.calibration.to_dict(),
        "layout": result.layout,
        "backend": result.backend,
        "mean_confidence": round(result.mean_confidence, 4),
    }


def write_preview(result: DigitizationResult, preview_out: str | Path, max_samples: int = 1000) -> None:
    preview_out = Path(preview_out)
    preview_out.parent.mkdir(parents=True, exist_ok=True)
    with open(preview_out, "w") as fh:
        json.dump(build_preview(result, max_samples), fh)
