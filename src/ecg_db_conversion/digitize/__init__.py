"""Digitization layer: ECG image/PDF -> per-lead millivolt signals."""

from .pipeline import digitize_file, digitize_image
from .result import DigitizationResult, GridCalibration, LeadSignal

__all__ = [
    "digitize_image",
    "digitize_file",
    "DigitizationResult",
    "GridCalibration",
    "LeadSignal",
]
