"""JobStore unit tests."""

from __future__ import annotations

from ecg_db_conversion.jobs.models import DigitizeParams, JobStatus
from ecg_db_conversion.jobs.store import JobStore


def _store(tmp_path):
    return JobStore(tmp_path / "jobs.sqlite3")


def test_create_and_get(tmp_path):
    store = _store(tmp_path)
    job = store.create_job(
        original_path="/x/a.png",
        original_filename="a.png",
        params=DigitizeParams(layout="auto"),
        webhook_url=None,
    )
    assert job.status == JobStatus.QUEUED
    fetched = store.get_job(job.id)
    assert fetched is not None
    assert fetched.params.layout == "auto"


def test_claim_is_atomic(tmp_path):
    store = _store(tmp_path)
    store.create_job(
        original_path="/x/a.png", original_filename="a.png",
        params=DigitizeParams(), webhook_url=None,
    )
    first = store.claim_next()
    second = store.claim_next()
    assert first is not None and first.status == JobStatus.RUNNING
    assert second is None  # only one queued job; not double-claimed


def test_complete_and_fail(tmp_path):
    store = _store(tmp_path)
    j1 = store.create_job(original_path="/x/a.png", original_filename="a.png",
                          params=DigitizeParams(), webhook_url=None)
    store.claim_next()
    store.complete(j1.id, pages=[{"page_index": 0}], summary={"n_pages": 1})
    assert store.get_job(j1.id).status == JobStatus.DONE

    j2 = store.create_job(original_path="/x/b.png", original_filename="b.png",
                          params=DigitizeParams(), webhook_url=None)
    store.claim_next()
    store.fail(j2.id, "boom")
    failed = store.get_job(j2.id)
    assert failed.status == JobStatus.ERROR and failed.error == "boom"


def test_requeue_stuck_running(tmp_path):
    store = _store(tmp_path)
    store.create_job(original_path="/x/a.png", original_filename="a.png",
                     params=DigitizeParams(), webhook_url=None)
    store.claim_next()  # -> RUNNING
    assert store.requeue_stuck_running() == 1
    assert store.claim_next() is not None  # back to claimable
