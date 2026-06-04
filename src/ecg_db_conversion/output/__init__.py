"""Output writers: turn a DigitizationResult into portal-compatible artifacts."""

from .parquet import write_signal
from .preview import build_preview, write_preview
from .provenance import build_provenance, write_provenance

__all__ = [
    "write_signal",
    "build_preview",
    "write_preview",
    "build_provenance",
    "write_provenance",
]
