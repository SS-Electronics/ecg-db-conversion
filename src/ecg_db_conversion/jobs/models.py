"""Job data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


@dataclass
class DigitizeParams:
    """Per-job digitization parameters (resolved from request + defaults)."""

    layout: str = "auto"
    sweep_mm_s: float = 25.0
    gain_mm_mV: float = 10.0
    target_fs: int = 500
    ocr: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "DigitizeParams":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class Job:
    id: str
    status: JobStatus
    created_at: str
    updated_at: str
    original_path: str
    original_filename: str
    params: DigitizeParams
    webhook_url: Optional[str] = None
    # populated on completion: one entry per digitized page
    pages: list[dict[str, Any]] = field(default_factory=list)
    summary: Optional[dict] = None
    error: Optional[str] = None

    def public_dict(self) -> dict:
        """JSON-safe view for API responses (no absolute server paths)."""
        return {
            "job_id": self.id,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "original_filename": self.original_filename,
            "params": self.params.to_dict(),
            "pages": self.pages,
            "summary": self.summary,
            "error": self.error,
        }
