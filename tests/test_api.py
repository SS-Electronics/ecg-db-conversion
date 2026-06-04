"""End-to-end API tests against the FastAPI app (offline stub backend)."""

from __future__ import annotations

import time

import cv2 as cv
from fastapi.testclient import TestClient

from ecg_db_conversion.api.app import create_app


def _client():
    return TestClient(create_app())


def test_health_and_layouts():
    with _client() as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        layouts = client.get("/layouts").json()
        assert "4x3+rhythm" in layouts["layouts"]
        assert "auto" in layouts["hints"]


def test_rejects_bad_extension():
    with _client() as client:
        r = client.post("/digitize", files={"file": ("note.txt", b"hello", "text/plain")})
        assert r.status_code == 415


def test_full_digitize_flow(clean_scan):
    img_bytes = cv.imencode(".png", cv.imread(str(clean_scan)))[1].tobytes()
    with _client() as client:
        r = client.post(
            "/digitize",
            files={"file": ("clean_scan.png", img_bytes, "image/png")},
            data={"layout": "4x3+rhythm", "target_fs": "200"},
        )
        assert r.status_code == 202
        job_id = r.json()["job_id"]

        # Poll until the background worker finishes.
        status = None
        for _ in range(100):
            job = client.get(f"/jobs/{job_id}").json()
            status = job["status"]
            if status in ("done", "error"):
                break
            time.sleep(0.1)
        assert status == "done", job

        assert job["summary"]["n_pages"] == 1
        page = job["pages"][0]
        assert page["n_leads"] == 12
        assert page["backend"] == "builtin"

        # Result artifacts are downloadable.
        sig = client.get(f"/jobs/{job_id}/pages/0/signal")
        assert sig.status_code == 200
        prev = client.get(f"/jobs/{job_id}/pages/0/preview").json()
        assert len(prev["leads"]) == 12
        prov = client.get(f"/jobs/{job_id}/pages/0/provenance").json()
        assert prov["source"] == "paper-ecg"
        orig = client.get(f"/jobs/{job_id}/original")
        assert orig.status_code == 200


def test_webhook_sender_retries_then_succeeds():
    """The webhook sender retries on 5xx and reports success on a 2xx."""
    import asyncio

    import httpx

    from ecg_db_conversion.jobs.webhook import send_webhook

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        # Fail once, then succeed.
        return httpx.Response(200 if calls["n"] >= 2 else 503)

    async def run() -> bool:
        transport = httpx.MockTransport(handler)
        # Patch AsyncClient to use the mock transport.
        orig_init = httpx.AsyncClient.__init__

        def patched_init(self, *a, **kw):  # noqa: ANN001
            kw["transport"] = transport
            orig_init(self, *a, **kw)

        httpx.AsyncClient.__init__ = patched_init  # type: ignore[method-assign]
        try:
            return await send_webhook("http://hook.local/cb", {"x": 1}, max_retries=3)
        finally:
            httpx.AsyncClient.__init__ = orig_init  # type: ignore[method-assign]

    ok = asyncio.run(run())
    assert ok is True
    assert calls["n"] == 2
