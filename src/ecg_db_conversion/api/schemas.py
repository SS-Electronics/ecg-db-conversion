"""Pydantic response models for the API."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    backend_default: str
    ocr_enabled: bool
    worker_concurrency: int


class JobAccepted(BaseModel):
    job_id: str
    status: str
    poll_url: str
    message: str = "queued; poll poll_url or wait for the webhook"


class PageResult(BaseModel):
    page_index: int
    backend: str
    backend_version: str
    layout: str
    mean_confidence: float
    per_lead_confidence: dict[str, float]
    auto_accepted: bool
    low_confidence_leads: list[str]
    n_leads: int
    signal_file: str
    warnings: list[str]
    urls: dict[str, str]


class JobResponse(BaseModel):
    job_id: str
    status: str
    created_at: str
    updated_at: str
    original_filename: str
    params: dict[str, Any]
    pages: list[dict[str, Any]] = []
    summary: Optional[dict[str, Any]] = None
    error: Optional[str] = None


class LayoutsResponse(BaseModel):
    layouts: list[str]
    hints: list[str]
    default: str
