"""Polite HTTP fetching utilities with timeouts, retries, rate limiting, and block detection."""

import logging
import time
from typing import Optional

import httpx

from app.config import (
    SCRAPE_DELAY_SECONDS,
    SCRAPE_MAX_RETRIES,
    SCRAPE_TIMEOUT_SECONDS,
)
from extractors.exceptions import ExtractionBlockedError, ExtractionError

logger = logging.getLogger("extractors.http")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

BLOCK_STATUS_CODES = {401, 403, 429}

BLOCK_HTML_MARKERS = (
    "validatecaptcha",
    "api-services-support@amazon.com",
    "sorry, we just need to make sure you're not a robot",
    "enter the characters you see below",
    "type the characters you see in this image",
    "cf-challenge",
    "challenge-platform",
    "just a moment...",
    "checking your browser before accessing",
    "px-captcha",
    "perimeterx",
    "are you a human?",
    "verify you are human",
    "recaptcha/api.js",
    "hcaptcha.com/1/api.js",
    "g-recaptcha",
    "robot or human?",
    "unusual traffic from your computer network",
    "access denied",
    "request blocked",
)


def is_blocked_response(status_code: int, html: str) -> bool:
    """Detect bot-protection, rate-limit, or CAPTCHA responses (never bypassed)."""
    if status_code in BLOCK_STATUS_CODES:
        return True

    lower = (html or "").lower()
    if status_code == 503 and ("captcha" in lower or "robot" in lower or "cloudflare" in lower):
        return True

    # Short challenge pages or explicit bot walls
    if len(lower) < 120_000:
        for marker in BLOCK_HTML_MARKERS:
            if marker in lower:
                return True

    return False


def create_http_client(timeout: Optional[float] = None) -> httpx.Client:
    """Create a configured httpx.Client for review fetching."""
    return httpx.Client(
        follow_redirects=True,
        timeout=timeout or SCRAPE_TIMEOUT_SECONDS,
        headers=dict(DEFAULT_HEADERS),
    )


def fetch_html(
    client: httpx.Client,
    url: str,
    max_retries: Optional[int] = None,
    delay_seconds: Optional[float] = None,
    is_paginated: bool = False,
) -> str:
    """Fetch HTML for a URL with polite rate limiting, bounded retries, and block detection."""
    retries = SCRAPE_MAX_RETRIES if max_retries is None else max_retries
    delay = SCRAPE_DELAY_SECONDS if delay_seconds is None else delay_seconds

    if is_paginated and delay > 0:
        time.sleep(delay)

    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            resp = client.get(url)
            text = resp.text or ""

            if is_blocked_response(resp.status_code, text):
                logger.info(f"Blocked/CAPTCHA detected fetching {url} (status={resp.status_code})")
                raise ExtractionBlockedError()

            if resp.status_code >= 500 and attempt < retries:
                time.sleep(min(2.0, 0.5 * (attempt + 1)))
                continue

            if resp.status_code >= 400:
                raise ExtractionError(
                    f"We couldn't fetch reviews from this site (HTTP {resp.status_code}), "
                    "please paste them or upload a CSV",
                    code="http_error",
                )

            return text
        except ExtractionError:
            raise
        except httpx.HTTPError as exc:
            last_exc = exc
            logger.warning(f"HTTP error fetching {url} (attempt {attempt + 1}/{retries + 1}): {exc}")
            if attempt < retries:
                time.sleep(min(2.0, 0.5 * (attempt + 1)))

    raise ExtractionError(
        "We couldn't fetch reviews from this site, please paste them or upload a CSV",
        code="network_error",
    ) from last_exc
