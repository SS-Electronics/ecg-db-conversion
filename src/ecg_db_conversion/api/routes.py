"""HTTP routes for the conversion service."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from .. import __version__
from ..config import Settings, get_settings
from ..digitize.layouts import LAYOUT_HINTS, LAYOUTS
from ..jobs.models import DigitizeParams
from ..jobs.store import JobStore
from ..jobs.worker import PREVIEW_NAME, PROVENANCE_NAME, _page_dir
from .schemas import (
    HealthResponse,
    JobAccepted,
    JobResponse,
    LayoutsResponse,
)

router = APIRouter()

ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".pdf"}


def get_store(request: Request) -> JobStore:
    return request.app.state.store


async def require_api_key(
    settings: Settings = Depends(get_settings),
    x_api_key: Optional[str] = Header(default=None),
) -> None:
    """Optional auth: enforced only when ECG_API_KEYS is configured."""
    if not settings.auth_enabled:
        return
    if x_api_key not in settings.api_key_set:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        version=__version__,
        backend_default="builtin",
        ocr_enabled=settings.ocr_enabled,
        worker_concurrency=settings.worker_concurrency,
    )


@router.get("/layouts", response_model=LayoutsResponse)
async def layouts(settings: Settings = Depends(get_settings)) -> LayoutsResponse:
    return LayoutsResponse(
        layouts=list(LAYOUTS.keys()),
        hints=LAYOUT_HINTS,
        default=settings.default_layout,
    )


@router.post("/digitize", response_model=JobAccepted, status_code=202)
async def digitize(
    request: Request,
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_api_key),
    file: UploadFile = File(...),
    layout: Optional[str] = Form(default=None),
    sweep_mm_s: Optional[float] = Form(default=None),
    gain_mm_mV: Optional[float] = Form(default=None),
    target_fs: Optional[int] = Form(default=None),
    ocr: Optional[bool] = Form(default=None),
    webhook_url: Optional[str] = Form(default=None),
) -> JobAccepted:
    """Accept a jpg/png/pdf ECG, queue a digitization job, return immediately."""
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(
            status_code=415,
            detail=f"unsupported file type {ext!r}; allowed: {sorted(ALLOWED_EXTS)}",
        )

    layout = layout or settings.default_layout
    if layout not in LAYOUT_HINTS:
        raise HTTPException(
            status_code=422, detail=f"invalid layout {layout!r}; valid: {LAYOUT_HINTS}"
        )

    # Stream to disk with a hard size cap.
    settings.ensure_dirs()
    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest = settings.originals_dir / stored_name
    max_bytes = int(settings.max_upload_mb * 1024 * 1024)
    size = 0
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413, detail=f"file exceeds {settings.max_upload_mb} MB limit"
                )
            out.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="empty file")

    params = DigitizeParams(
        layout=layout,
        sweep_mm_s=sweep_mm_s if sweep_mm_s is not None else settings.default_sweep_mm_s,
        gain_mm_mV=gain_mm_mV if gain_mm_mV is not None else settings.default_gain_mm_mv,
        target_fs=target_fs if target_fs is not None else settings.target_sampling_rate_hz,
        ocr=ocr if ocr is not None else settings.ocr_enabled,
    )
    store: JobStore = get_store(request)
    job = store.create_job(
        original_path=str(dest),
        original_filename=filename,
        params=params,
        webhook_url=webhook_url,
    )
    return JobAccepted(
        job_id=job.id,
        status=job.status.value,
        poll_url=f"{settings.public_base()}/jobs/{job.id}",
    )


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, store: JobStore = Depends(get_store)) -> JobResponse:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return JobResponse(**job.public_dict())


@router.get("/jobs")
async def list_jobs(limit: int = 50, store: JobStore = Depends(get_store)) -> dict:
    return {"jobs": [j.public_dict() for j in store.list_jobs(limit=limit)]}


@router.get("/jobs/{job_id}/original")
async def get_original(job_id: str, store: JobStore = Depends(get_store)) -> FileResponse:
    job = store.get_job(job_id)
    if job is None or not Path(job.original_path).exists():
        raise HTTPException(status_code=404, detail="original not found")
    return FileResponse(job.original_path, filename=job.original_filename)


def _serve_page_file(settings: Settings, store: JobStore, job_id: str, page: int, name: str) -> FileResponse:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    path = _page_dir(settings, job_id, page) / name
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{name} not ready for page {page}")
    return FileResponse(str(path))


@router.get("/jobs/{job_id}/pages/{page}/signal")
async def get_signal(
    job_id: str,
    page: int,
    settings: Settings = Depends(get_settings),
    store: JobStore = Depends(get_store),
) -> FileResponse:
    # parquet by default, csv if pyarrow fell back
    pdir = _page_dir(settings, job_id, page)
    for name in ("ecg.parquet", "ecg.csv"):
        if (pdir / name).exists():
            return FileResponse(str(pdir / name))
    raise HTTPException(status_code=404, detail=f"signal not ready for page {page}")


@router.get("/jobs/{job_id}/pages/{page}/preview")
async def get_preview(
    job_id: str,
    page: int,
    settings: Settings = Depends(get_settings),
    store: JobStore = Depends(get_store),
) -> FileResponse:
    return _serve_page_file(settings, store, job_id, page, PREVIEW_NAME)


@router.get("/jobs/{job_id}/pages/{page}/provenance")
async def get_provenance(
    job_id: str,
    page: int,
    settings: Settings = Depends(get_settings),
    store: JobStore = Depends(get_store),
) -> FileResponse:
    return _serve_page_file(settings, store, job_id, page, PROVENANCE_NAME)
