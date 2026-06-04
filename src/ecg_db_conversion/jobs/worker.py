"""Background job worker.

Runs ``worker_concurrency`` asyncio loops. Each loop claims a queued job, runs
the (blocking) CV digitization in a thread executor so the event loop stays free,
writes Parquet + preview + provenance per page, marks the job done, and delivers
the completion webhook.
"""

from __future__ import annotations

import asyncio
import logging
import traceback
from pathlib import Path

from ..config import Settings
from ..digitize import digitize_file
from ..output import write_preview, write_provenance, write_signal
from .models import Job
from .store import JobStore
from .webhook import send_webhook

logger = logging.getLogger("ecg_db_conversion.worker")

SIGNAL_NAME = "ecg.parquet"
PREVIEW_NAME = "preview.json"
PROVENANCE_NAME = "provenance.json"


def _page_dir(settings: Settings, job_id: str, page_index: int) -> Path:
    return settings.results_dir / job_id / f"page-{page_index:02d}"


def _process_job_blocking(settings: Settings, job: Job) -> tuple[list[dict], dict]:
    """The blocking part: digitize + write files. Runs in a thread executor."""
    p = job.params
    results = digitize_file(
        job.original_path,
        pages_dir=settings.results_dir / job.id / "pages",
        layout_hint=p.layout,
        sweep_mm_s=p.sweep_mm_s,
        gain_mm_mV=p.gain_mm_mV,
        target_fs=p.target_fs,
        ocr=p.ocr,
    )

    base = settings.public_base()
    pages: list[dict] = []
    for i, result in enumerate(results):
        out_dir = _page_dir(settings, job.id, i)
        out_dir.mkdir(parents=True, exist_ok=True)

        signal_warnings = write_signal(result, out_dir / SIGNAL_NAME)
        result.warnings.extend(signal_warnings)
        write_preview(result, out_dir / PREVIEW_NAME)
        prov = write_provenance(
            result,
            out_dir / PROVENANCE_NAME,
            autoaccept_confidence=settings.autoaccept_confidence,
            original_filename=job.original_filename,
            page_index=i,
        )
        # parquet may have fallen back to csv
        signal_file = SIGNAL_NAME if (out_dir / SIGNAL_NAME).exists() else "ecg.csv"

        pages.append(
            {
                "page_index": i,
                "backend": result.backend,
                "backend_version": result.backend_version,
                "layout": result.layout,
                "mean_confidence": round(result.mean_confidence, 4),
                "per_lead_confidence": result.per_lead_confidence,
                "auto_accepted": prov["auto_accepted"],
                "low_confidence_leads": prov["low_confidence_leads"],
                "n_leads": len(result.leads),
                "signal_file": signal_file,
                "warnings": result.warnings,
                "urls": {
                    "signal": f"{base}/jobs/{job.id}/pages/{i}/signal",
                    "preview": f"{base}/jobs/{job.id}/pages/{i}/preview",
                    "provenance": f"{base}/jobs/{job.id}/pages/{i}/provenance",
                },
            }
        )

    backends = {pg["backend"] for pg in pages}
    summary = {
        "n_pages": len(pages),
        "backends": sorted(backends),
        "synthetic_only": backends == {"builtin"},
        "mean_confidence": round(
            sum(pg["mean_confidence"] for pg in pages) / len(pages), 4
        )
        if pages
        else 0.0,
        "auto_accepted": all(pg["auto_accepted"] for pg in pages) if pages else False,
        "original_url": f"{base}/jobs/{job.id}/original",
    }
    return pages, summary


async def _run_one(settings: Settings, store: JobStore, job: Job) -> None:
    loop = asyncio.get_running_loop()
    try:
        pages, summary = await loop.run_in_executor(
            None, _process_job_blocking, settings, job
        )
        store.complete(job.id, pages=pages, summary=summary)
        logger.info("job %s done: %d page(s), backends=%s", job.id, len(pages), summary["backends"])
        status = "done"
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
        logger.error("job %s failed: %s\n%s", job.id, err, traceback.format_exc())
        store.fail(job.id, err)
        pages, summary, status = [], None, "error"

    if job.webhook_url:
        fresh = store.get_job(job.id)
        payload = {
            "job_id": job.id,
            "status": status,
            "original_filename": job.original_filename,
            "pages": fresh.pages if fresh else pages,
            "summary": fresh.summary if fresh else summary,
            "error": fresh.error if fresh else None,
        }
        await send_webhook(
            job.webhook_url,
            payload,
            timeout_s=settings.webhook_timeout_s,
            max_retries=settings.webhook_max_retries,
        )


async def _worker_loop(settings: Settings, store: JobStore, idle_sleep: float = 0.5) -> None:
    while True:
        job = store.claim_next()
        if job is None:
            await asyncio.sleep(idle_sleep)
            continue
        await _run_one(settings, store, job)


def start_workers(settings: Settings, store: JobStore) -> list[asyncio.Task]:
    """Spawn ``worker_concurrency`` worker loops; return their tasks."""
    requeued = store.requeue_stuck_running()
    if requeued:
        logger.info("requeued %d stuck RUNNING job(s) on startup", requeued)
    n = max(1, settings.worker_concurrency)
    return [asyncio.create_task(_worker_loop(settings, store)) for _ in range(n)]
