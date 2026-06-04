"""Optional OCR metadata extraction.

Reads the free text printed on an ECG (patient/date/rate) with Tesseract via
``pytesseract`` (an optional dependency; install the ``ocr`` extra and the
``tesseract-ocr`` system package), then parses the recognised fields with
tolerant regexes. Every field is best-effort: missing fields are omitted.
"""

from __future__ import annotations

import re

import numpy as np

_HR_RE = re.compile(r"(\d{2,3})\s*(?:bpm|/min|min)", re.IGNORECASE)
_DATE_RE = re.compile(r"\b(\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4})\b")
_AGE_RE = re.compile(r"\bage[:\s]*?(\d{1,3})\b", re.IGNORECASE)
_SEX_RE = re.compile(r"\b(male|female|man|woman|[MF])\b", re.IGNORECASE)


def extract_metadata(image_bgr: np.ndarray) -> str:
    """Return cleaned OCR text for a BGR image. Raises if Tesseract is missing."""
    from pytesseract import pytesseract

    text = pytesseract.image_to_string(image_bgr)
    text = re.sub(r"[^a-zA-Z0-9\s\t\n/\\.,-]+", "", text)
    text = re.sub(r"(\n|\s|\t)(\n|\s|\t)+", r"\1", text)
    return text.strip()


def parse_metadata(text: str | None) -> dict:
    """Return a dict of recognised fields plus the raw text under ``_raw``."""
    if not text:
        return {}
    fields: dict[str, object] = {"_raw": text}

    hr = _HR_RE.search(text)
    if hr:
        fields["heart_rate_bpm"] = int(hr.group(1))

    dates = _DATE_RE.findall(text)
    if dates:
        fields["dates"] = dates

    age = _AGE_RE.search(text)
    if age:
        fields["age"] = int(age.group(1))

    sex = _SEX_RE.search(text)
    if sex:
        token = sex.group(1).lower()
        fields["sex"] = {"m": "male", "f": "female", "man": "male", "woman": "female"}.get(
            token, token
        )
    return fields
