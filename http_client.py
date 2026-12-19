"""Shared async HTTP helpers: timeout, retries with backoff, descriptive User-Agent."""

from __future__ import annotations

import asyncio
import logging
import ssl
from functools import lru_cache
from typing import Any

import certifi
import httpx

import config

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class SourceError(Exception):
    """Raised when an upstream source cannot return a usable response."""


@lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    """Build the TLS context once; loading the CA bundle per client is slow."""
    return ssl.create_default_context(cafile=certifi.where())


def new_client() -> httpx.AsyncClient:
    """Create an AsyncClient with the project's timeout and headers."""
    return httpx.AsyncClient(
        verify=_ssl_context(),
        timeout=config.HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": config.USER_AGENT},
        follow_redirects=True,
    )


async def request(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: Any = None,
    headers: dict[str, str] | None = None,
    retry_timeouts: bool = True,
) -> httpx.Response:
    """Send a request, retrying transport errors and 429/5xx responses with backoff.

    Each attempt has an overall deadline of ``HTTP_TIMEOUT_SECONDS``, so a response
    that keeps trickling in cannot exceed it. With ``retry_timeouts=False`` a timed-out
    attempt is not retried (used for slow sources).

    Raises:
        SourceError: if every attempt fails or the final status is an error.

    """
    last_error: str = "unknown error"
    attempts = config.HTTP_RETRIES + 1
    deadline = config.HTTP_TIMEOUT_SECONDS
    async with new_client() as client:
        for attempt in range(attempts):
            try:
                resp = await asyncio.wait_for(
                    client.request(method, url, params=params, json=json_body,
                                   headers=headers),
                    timeout=deadline,
                )
                if resp.status_code in RETRYABLE_STATUS and attempt < attempts - 1:
                    last_error = f"HTTP {resp.status_code}"
                else:
                    if resp.is_error:
                        raise SourceError(
                            f"HTTP {resp.status_code} from {url} after {attempt + 1} attempt(s)"
                        )
                    return resp
            except (httpx.TimeoutException, asyncio.TimeoutError):
                last_error = f"timed out after {deadline:g} s"
                if not retry_timeouts:
                    raise SourceError(f"{url} {last_error}") from None
            except httpx.TransportError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            if attempt < attempts - 1:
                delay = config.HTTP_BACKOFF_SECONDS * (2**attempt)
                log.warning("retry %d for %s after %s", attempt + 1, url, last_error)
                await asyncio.sleep(delay)
    raise SourceError(f"{url} failed after {attempts} attempts: {last_error}")


async def get_json(url: str, params: dict[str, Any] | None = None) -> Any:
    """GET a URL and decode the JSON body."""
    resp = await request("GET", url, params=params)
    try:
        return resp.json()
    except ValueError as exc:
        raise SourceError(f"invalid JSON from {url}") from exc


async def post_json(url: str, body: Any) -> Any:
    """POST a JSON body and decode the JSON response."""
    resp = await request("POST", url, json_body=body)
    try:
        return resp.json()
    except ValueError as exc:
        raise SourceError(f"invalid JSON from {url}") from exc
