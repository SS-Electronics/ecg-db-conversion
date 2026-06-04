"""Single-image and single-file digitization pipeline.

Flow per page:
  decode -> (auto)detect layout -> estimate grid scale
         -> backend digitization (builtin placeholder by default)
         -> optional OCR metadata
         -> DigitizationResult

The result types match the portal's ingest contract; the output writers in
``ecg_db_conversion.output`` turn them into Parquet + preview + provenance.

To plug in a real digitization backend, implement a function returning a
:class:`DigitizationResult` (see ``builtin_backend.digitize_builtin`` for the
signature) and swap it in below.
"""

from __future__ import annotations

from pathlib import Path

import cv2 as cv
import numpy as np

from .builtin_backend import digitize_builtin
from .calibration import estimate_px_per_mm
from .layout_detect import detect_layout
from .ocr import extract_metadata
from .pdf import is_pdf, split_pdf
from .result import DigitizationResult


def digitize_image(
    image_bgr: np.ndarray,
    *,
    image_path: str,
    layout_hint: str = "auto",
    sweep_mm_s: float = 25.0,
    gain_mm_mV: float = 10.0,
    target_fs: int = 500,
    ocr: bool = False,
) -> DigitizationResult:
    """Digitize one already-decoded BGR ECG page."""
    if layout_hint == "auto":
        layout_name, layout_conf = detect_layout(image_bgr)
        layout_warn = [f"layout auto-detected as {layout_name} (confidence {layout_conf:.2f})"]
    else:
        layout_name, layout_warn = layout_hint, []

    px_per_mm, px_detected = estimate_px_per_mm(image_bgr)

    result = digitize_builtin(
        image_bgr,
        layout_name=layout_name,
        target_fs=target_fs,
        sweep_mm_s=sweep_mm_s,
        gain_mm_mV=gain_mm_mV,
        px_per_mm=px_per_mm,
        px_detected=px_detected,
        image_path=image_path,
    )

    if ocr:
        try:
            result.metadata_text = extract_metadata(image_bgr)
        except Exception as exc:  # noqa: BLE001 - OCR is best-effort
            result.warnings.append(f"OCR failed: {type(exc).__name__}: {exc}")

    result.warnings = layout_warn + result.warnings
    return result


def _decode(path: str | Path) -> np.ndarray:
    img = cv.imread(str(path))
    if img is None:
        raise FileNotFoundError(f"could not decode image {path}")
    return img


def digitize_file(
    path: str | Path,
    *,
    pages_dir: str | Path | None = None,
    **kwargs,
) -> list[DigitizationResult]:
    """Digitize an image or (multi-page) PDF; return one result per page."""
    path = Path(path)
    if is_pdf(path):
        if pages_dir is None:
            pages_dir = path.parent / f"{path.stem}_pages"
        page_paths = split_pdf(path, pages_dir)
        return [
            digitize_image(_decode(pp), image_path=str(pp), **kwargs) for pp in page_paths
        ]
    return [digitize_image(_decode(path), image_path=str(path), **kwargs)]
