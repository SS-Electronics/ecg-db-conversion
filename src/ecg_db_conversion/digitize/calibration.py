"""Estimate the printed grid scale (pixels per millimetre).

Amplitude calibration (mV) is recovered by the digitization backend from the
reference pulses, so px_per_mm is informational: it lets a reviewer sanity-check
the time axis and flags pages where the grid could not be read (``detected=False``).
"""

from __future__ import annotations

import cv2 as cv
import numpy as np


def estimate_px_per_mm(image_bgr: np.ndarray) -> tuple[float, bool]:
    """Return (px_per_mm, detected).

    The standard ECG grid has 1 mm minor squares. We isolate the (usually
    red/pink) gridlines, build vertical and horizontal projection profiles, and
    read the dominant period via autocorrelation. If the period is implausible we
    fall back to a default and report ``detected=False``.
    """
    default_px_per_mm = 8.0  # ~200 dpi scan at 25.4 mm/inch
    h, w = image_bgr.shape[:2]
    hsv = cv.cvtColor(image_bgr, cv.COLOR_BGR2HSV)
    # Grid is light/low-saturation-removed: keep pixels that are NOT near-white and
    # NOT near-black ink (the pink grid sits in between).
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    grid_mask = ((sat > 25) & (val > 80) & (val < 245)).astype(np.float64)

    period_x = _dominant_period(grid_mask.sum(axis=0))
    period_y = _dominant_period(grid_mask.sum(axis=1))
    periods = [p for p in (period_x, period_y) if p is not None]
    if not periods:
        return default_px_per_mm, False

    px_per_mm = float(np.mean(periods))
    # Plausibility: a 1 mm square between ~3 and ~30 px covers 75-750 dpi.
    if not (3.0 <= px_per_mm <= 30.0):
        return default_px_per_mm, False
    return px_per_mm, True


def _dominant_period(profile: np.ndarray, min_lag: int = 3, max_lag: int = 30) -> float | None:
    """Dominant period of a 1-D projection profile via autocorrelation."""
    profile = profile - profile.mean()
    if np.allclose(profile, 0):
        return None
    corr = np.correlate(profile, profile, mode="full")
    corr = corr[corr.size // 2 :]  # non-negative lags
    hi = min(max_lag, corr.size - 1)
    if hi <= min_lag:
        return None
    window = corr[min_lag : hi + 1]
    if window.size == 0 or window.max() <= 0:
        return None
    lag = int(np.argmax(window)) + min_lag
    return float(lag)
