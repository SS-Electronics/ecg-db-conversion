"""Shared test fixtures.

Tests run offline and deterministically: the builtin backend is synthetic and
self-contained, and ECG_DATA_DIR points storage at a temp dir per session.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest

# Configure environment BEFORE importing the app/config (settings are cached).
_TMP = tempfile.mkdtemp(prefix="ecgconv-test-")
os.environ.setdefault("ECG_DATA_DIR", _TMP)
os.environ.setdefault("ECG_TARGET_SAMPLING_RATE_HZ", "200")


def _render_ecg_page(width: int = 1000, height: int = 700, noise: float = 0.0) -> np.ndarray:
    """A simple synthetic 12-lead-ish page: pink grid + 4 dark wavy traces."""
    img = np.full((height, width, 3), 255, np.uint8)
    # pink grid
    for x in range(0, width, 10):
        cv.line(img, (x, 0), (x, height), (200, 200, 255), 1)
    for y in range(0, height, 10):
        cv.line(img, (0, y), (width, y), (200, 200, 255), 1)
    for x in range(0, width, 50):
        cv.line(img, (x, 0), (x, height), (150, 150, 255), 1)
    for y in range(0, height, 50):
        cv.line(img, (0, y), (width, y), (150, 150, 255), 1)
    # 4 horizontal trace bands with a small reference pulse at the left
    bands = [int(height * f) for f in (0.2, 0.4, 0.6, 0.8)]
    for bi, cy in enumerate(bands):
        # reference pulse
        cv.rectangle(img, (10, cy - 30), (25, cy), (0, 0, 0), 1)
        xs = np.arange(40, width - 10)
        ys = cy - (20 * np.sin(xs / (12 + bi) ) + 25 * np.exp(-((xs % 120 - 60) ** 2) / 50)).astype(int)
        for x, y in zip(xs, ys):
            cv.circle(img, (int(x), int(np.clip(y, 0, height - 1))), 1, (0, 0, 0), -1)
    if noise > 0:
        n = np.random.default_rng(0).normal(0, noise * 255, img.shape)
        img = np.clip(img.astype(float) + n, 0, 255).astype(np.uint8)
    return img


@pytest.fixture
def clean_scan(tmp_path: Path) -> Path:
    path = tmp_path / "clean_scan.png"
    cv.imwrite(str(path), _render_ecg_page())
    return path


@pytest.fixture
def phone_photo(tmp_path: Path) -> Path:
    path = tmp_path / "phone_photo.png"
    cv.imwrite(str(path), _render_ecg_page(noise=0.05))
    return path


@pytest.fixture
def data_dir() -> Path:
    return Path(os.environ["ECG_DATA_DIR"])
