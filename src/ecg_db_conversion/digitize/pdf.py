"""Split a multi-page PDF into per-page PNG images.

A scanned ECG PDF may carry several pages (e.g. a 12-lead page plus a rhythm
page). The pipeline digitizes each page independently. Requires poppler
(``pdftoppm``); the Docker image installs ``poppler-utils``.
"""

from __future__ import annotations

from pathlib import Path

import cv2 as cv
import numpy as np


def is_pdf(path: str | Path) -> bool:
    return Path(path).suffix.lower() == ".pdf"


def split_pdf(pdf_path: str | Path, out_dir: str | Path, dpi: int = 200) -> list[Path]:
    """Render each PDF page to ``out_dir/page-{n}.png``; return the page paths."""
    from pdf2image import convert_from_path

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = convert_from_path(str(pdf_path), dpi=dpi)
    paths: list[Path] = []
    for i, page in enumerate(pages, start=1):
        bgr = cv.cvtColor(np.array(page), cv.COLOR_RGB2BGR)
        out = out_dir / f"page-{i:02d}.png"
        cv.imwrite(str(out), bgr)
        paths.append(out)
    return paths
