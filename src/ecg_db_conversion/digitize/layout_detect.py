"""Auto-detect the paper ECG layout.

A pragmatic detector: it counts the horizontal signal bands in the page and maps
that count to one of the known layouts. It is a heuristic, not ground truth, so
the resolved layout is always reported back in the result for review, and the
caller can override it with an explicit ``layout_hint``.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np
from scipy.signal import find_peaks

# Number of horizontal signal bands -> best-guess layout name.
_BANDS_TO_LAYOUT = {
    1: "rhythm",
    3: "4x3",
    4: "4x3+rhythm",
    6: "6x2",
}


def count_signal_bands(gray: np.ndarray) -> int:
    """Estimate how many horizontal trace bands the page contains.

    Works on the row-wise standard-deviation profile of the (inverted) ink: each
    trace band shows up as a peak of high vertical variance.
    """
    inv = 255 - gray
    row_energy = inv.std(axis=1).astype(np.float64)
    if row_energy.max() > 0:
        row_energy = row_energy / row_energy.max()
    # Smooth so a single wavy trace counts as one band, not many.
    k = max(3, gray.shape[0] // 100)
    kernel = np.ones(k) / k
    smoothed = np.convolve(row_energy, kernel, mode="same")
    min_distance = max(1, int(gray.shape[0] * 0.08))
    peaks, _ = find_peaks(smoothed, distance=min_distance, prominence=0.10)
    return int(len(peaks))


def detect_layout(image_bgr: np.ndarray) -> tuple[str, float]:
    """Return (layout_name, confidence) for a BGR page.

    Confidence is a coarse 0..1 score: 0.8 when the band count maps cleanly to a
    known layout, 0.4 when we fall back to the most common clinical printout.
    """
    gray = cv.cvtColor(image_bgr, cv.COLOR_BGR2GRAY)
    bands = count_signal_bands(gray)
    # Snap to the nearest supported band count.
    if bands in _BANDS_TO_LAYOUT:
        return _BANDS_TO_LAYOUT[bands], 0.8
    if bands >= 6:
        return "6x2", 0.6
    if bands == 2:
        return "4x3", 0.5
    # Unknown -> most common clinical printout, low confidence.
    return "4x3+rhythm", 0.4
