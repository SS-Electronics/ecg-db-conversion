"""Per-lead confidence scoring.

A digitization backend emits a signal but not necessarily a trust signal. The
portal's ingest gate needs a per-lead 0..1 confidence so low-quality leads are
flagged for human review and never silently auto-approved. This computes a
heuristic score from properties of the recovered trace.
"""

from __future__ import annotations

import numpy as np


def lead_confidence(samples_mV: np.ndarray, expected_len: int) -> float:
    """Score one lead's recovered trace in [0, 1].

    Penalises: missing samples (NaN / short), a flat-line (no QRS dynamics),
    saturation/clipping, and physiologically implausible amplitude. These are the
    failure modes that show up when a backend mis-tracks a faint or broken trace.
    """
    arr = np.asarray(samples_mV, dtype=np.float64)
    finite = arr[np.isfinite(arr)]
    if finite.size < 2 or expected_len <= 0:
        return 0.0

    # 1. Completeness: how much of the expected window we actually recovered.
    completeness = min(1.0, finite.size / expected_len)

    # 2. Dynamic range: a real lead swings; a flat extraction does not. Typical
    #    QRS is ~0.5-2 mV, so reward a peak-to-peak around there.
    ptp = float(np.nanmax(finite) - np.nanmin(finite))
    dynamic = _bell(ptp, lo=0.2, ideal=1.2, hi=6.0)

    # 3. Saturation: many samples pinned at the extremes => clipped/mis-tracked.
    extremes = np.isclose(finite, finite.max()) | np.isclose(finite, finite.min())
    sat_frac = extremes.mean()
    saturation = 1.0 - min(1.0, max(0.0, (sat_frac - 0.05) / 0.45))

    # 4. Smoothness: huge sample-to-sample jumps signal tracking errors.
    diffs = np.abs(np.diff(finite))
    jump = float(np.percentile(diffs, 99)) if diffs.size else 0.0
    smoothness = _bell(jump, lo=0.0, ideal=0.1, hi=2.0)

    score = completeness * (0.35 * dynamic + 0.25 * saturation + 0.20 * smoothness + 0.20)
    return float(round(min(1.0, max(0.0, score)), 4))


def _bell(x: float, lo: float, ideal: float, hi: float) -> float:
    """Triangular membership: 0 at/below lo and at/above hi, 1 at ideal."""
    if x <= lo or x >= hi:
        return 0.0
    if x == ideal:
        return 1.0
    if x < ideal:
        return (x - lo) / (ideal - lo)
    return (hi - x) / (hi - ideal)
