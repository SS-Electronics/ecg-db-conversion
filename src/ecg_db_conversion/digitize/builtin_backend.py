"""Builtin digitization backend.

This is the default backend the service ships with. It is a self-contained,
dependency-light **placeholder**: it synthesises a plausible PQRST trace per
lead, deterministically seeded from the image's own pixel statistics, so the
whole system (jobs, API, preview, output contract, tests) is buildable and
runnable out of the box.

It is NOT a real image-to-signal digitizer. Every result is tagged
``backend="builtin"`` and carries a warning so downstream never mistakes the
synthetic output for a real digitization. Replace this with a real backend (a CV
or ML model) by implementing a function with the same signature that returns a
:class:`DigitizationResult`, and calling it from ``pipeline.digitize_image``.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np

from .layouts import LAYOUTS, STANDARD_12_LEADS
from .result import DigitizationResult, GridCalibration, LeadSignal

BACKEND_NAME = "builtin"
BACKEND_VERSION = "builtin-1"
PLACEHOLDER_WARNING = (
    "builtin backend: signal is synthetic, not a real digitization. "
    "Replace with a real backend before any clinical or dataset use."
)


def _synthetic_beat(n: int, amp: float, rng: np.random.Generator) -> np.ndarray:
    """One synthetic ECG-like trace of ``n`` samples scaled to ~``amp`` mV."""
    t = np.linspace(0, 1, n, endpoint=False)
    hr = rng.uniform(60, 80)
    beats = max(1, int(round(hr / 60 * (n / 250))))
    sig = np.zeros(n)
    for b in range(beats):
        c = (b + 0.5) / beats
        sig += 0.15 * np.exp(-((t - (c - 0.06)) ** 2) / (2 * 0.008**2))   # P
        sig += 1.00 * np.exp(-((t - c) ** 2) / (2 * 0.004**2))            # R
        sig -= 0.20 * np.exp(-((t - (c - 0.012)) ** 2) / (2 * 0.003**2))  # Q
        sig -= 0.25 * np.exp(-((t - (c + 0.012)) ** 2) / (2 * 0.003**2))  # S
        sig += 0.30 * np.exp(-((t - (c + 0.10)) ** 2) / (2 * 0.012**2))   # T
    sig = sig * amp + rng.normal(0, 0.01, n)
    return sig.astype(np.float32)


def digitize_builtin(
    image_bgr: np.ndarray,
    *,
    layout_name: str,
    target_fs: int,
    sweep_mm_s: float,
    gain_mm_mV: float,
    px_per_mm: float,
    px_detected: bool,
    image_path: str,
) -> DigitizationResult:
    """Produce a deterministic synthetic result for one page."""
    gray = cv.cvtColor(image_bgr, cv.COLOR_BGR2GRAY)
    seed = int(gray.astype(np.int64).sum() % (2**32))
    rng = np.random.default_rng(seed)

    spec = LAYOUTS.get(layout_name, LAYOUTS["4x3+rhythm"])
    ncols = spec["ncols"]
    rhythm_leads = set(spec["rhythm"])
    duration_grid = 10.0 / ncols

    leads: list[LeadSignal] = []
    for name in STANDARD_12_LEADS:
        is_rhythm = name in rhythm_leads or (layout_name == "rhythm" and name == "II")
        dur = 10.0 if is_rhythm else duration_grid
        n = max(2, int(round(dur * target_fs)))
        amp = rng.uniform(0.6, 1.4)
        samples = _synthetic_beat(n, amp, rng)
        leads.append(LeadSignal(lead=name, samples_mV=samples, confidence=0.5, bbox=None))

    calibration = GridCalibration(
        mm_per_s=sweep_mm_s,
        mm_per_mV=gain_mm_mV,
        px_per_mm=px_per_mm,
        detected=px_detected,
        sampling_rate_hz=float(target_fs),
    )
    return DigitizationResult(
        leads=leads,
        calibration=calibration,
        layout=layout_name,
        backend=BACKEND_NAME,
        backend_version=BACKEND_VERSION,
        image_path=image_path,
        warnings=[PLACEHOLDER_WARNING],
    )
