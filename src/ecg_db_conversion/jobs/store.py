"""SQLite-backed job store.

Self-contained (one file under the data dir), survives restarts, no external
infra. Job claiming uses an atomic UPDATE ... WHERE status='queued' so multiple
worker tasks never pick up the same job.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import DigitizeParams, Job, JobStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id              TEXT PRIMARY KEY,
    status          TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    original_path   TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    params          TEXT NOT NULL,
    webhook_url     TEXT,
    pages           TEXT NOT NULL DEFAULT '[]',
    summary         TEXT,
    error           TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, created_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore:
    """Thread-safe SQLite job store. One instance shared process-wide."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        with self._conn:
            self._conn.executescript(_SCHEMA)

    # -- row <-> Job ------------------------------------------------------
    def _row_to_job(self, row: sqlite3.Row) -> Job:
        return Job(
            id=row["id"],
            status=JobStatus(row["status"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            original_path=row["original_path"],
            original_filename=row["original_filename"],
            params=DigitizeParams.from_dict(json.loads(row["params"])),
            webhook_url=row["webhook_url"],
            pages=json.loads(row["pages"] or "[]"),
            summary=json.loads(row["summary"]) if row["summary"] else None,
            error=row["error"],
        )

    # -- writes -----------------------------------------------------------
    def create_job(
        self,
        *,
        original_path: str,
        original_filename: str,
        params: DigitizeParams,
        webhook_url: Optional[str],
    ) -> Job:
        job_id = uuid.uuid4().hex
        now = _now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO jobs (id, status, created_at, updated_at, original_path, "
                "original_filename, params, webhook_url) VALUES (?,?,?,?,?,?,?,?)",
                (
                    job_id,
                    JobStatus.QUEUED.value,
                    now,
                    now,
                    original_path,
                    original_filename,
                    json.dumps(params.to_dict()),
                    webhook_url,
                ),
            )
        return self.get_job(job_id)  # type: ignore[return-value]

    def claim_next(self) -> Optional[Job]:
        """Atomically move the oldest queued job to running and return it."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT id FROM jobs WHERE status=? ORDER BY created_at LIMIT 1",
                (JobStatus.QUEUED.value,),
            ).fetchone()
            if row is None:
                return None
            updated = self._conn.execute(
                "UPDATE jobs SET status=?, updated_at=? WHERE id=? AND status=?",
                (JobStatus.RUNNING.value, _now(), row["id"], JobStatus.QUEUED.value),
            )
            if updated.rowcount == 0:
                return None
            claimed = self._conn.execute(
                "SELECT * FROM jobs WHERE id=?", (row["id"],)
            ).fetchone()
        return self._row_to_job(claimed)

    def complete(self, job_id: str, *, pages: list[dict], summary: dict) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE jobs SET status=?, updated_at=?, pages=?, summary=? WHERE id=?",
                (
                    JobStatus.DONE.value,
                    _now(),
                    json.dumps(pages),
                    json.dumps(summary),
                    job_id,
                ),
            )

    def fail(self, job_id: str, error: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE jobs SET status=?, updated_at=?, error=? WHERE id=?",
                (JobStatus.ERROR.value, _now(), error, job_id),
            )

    # -- reads ------------------------------------------------------------
    def get_job(self, job_id: str) -> Optional[Job]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(self, limit: int = 100) -> list[Job]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def requeue_stuck_running(self) -> int:
        """On startup, push any RUNNING jobs (from a prior crash) back to QUEUED."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE jobs SET status=?, updated_at=? WHERE status=?",
                (JobStatus.QUEUED.value, _now(), JobStatus.RUNNING.value),
            )
            return cur.rowcount

    def close(self) -> None:
        with self._lock:
            self._conn.close()
