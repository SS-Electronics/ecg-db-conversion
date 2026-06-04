"""Fire-and-retry webhook delivery on job completion."""

from __future__ import annotations

import asyncio
import logging

import httpx

logger = logging.getLogger("ecg_db_conversion.webhook")


async def send_webhook(
    url: str,
    payload: dict,
    *,
    timeout_s: float = 10.0,
    max_retries: int = 3,
) -> bool:
    """POST ``payload`` to ``url`` with exponential backoff. Returns success."""
    delay = 1.0
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        for attempt in range(1, max_retries + 1):
            try:
                resp = await client.post(url, json=payload)
                if resp.status_code < 400:
                    return True
                logger.warning(
                    "webhook %s returned %s (attempt %d/%d)",
                    url,
                    resp.status_code,
                    attempt,
                    max_retries,
                )
            except httpx.HTTPError as exc:
                logger.warning(
                    "webhook %s failed (attempt %d/%d): %s", url, attempt, max_retries, exc
                )
            if attempt < max_retries:
                await asyncio.sleep(delay)
                delay *= 2
    logger.error("webhook %s gave up after %d attempts", url, max_retries)
    return False
