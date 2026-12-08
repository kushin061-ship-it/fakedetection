"""Optional JS-rendered Playwright & third-party review API providers (disabled by default)."""

import logging
from typing import Any, Dict, Optional

import httpx

from app.config import (
    ENABLE_PLAYWRIGHT,
    PLAYWRIGHT_TIMEOUT_MS,
    REVIEW_API_ENABLED,
    REVIEW_API_KEY,
    REVIEW_API_URL,
)
from extractors.parsing import deduplicate_reviews, normalize_review_dict

logger = logging.getLogger("extractors.optional")


def fetch_html_with_playwright(url: str) -> Optional[str]:
    """Render a JS-heavy page with Playwright if explicitly enabled via ENABLE_PLAYWRIGHT=true."""
    if not ENABLE_PLAYWRIGHT:
        return None

    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        logger.warning(
            "ENABLE_PLAYWRIGHT is true, but playwright is not installed. Skipping headless fallback."
        )
        return None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
            page.goto(url, wait_until="networkidle", timeout=PLAYWRIGHT_TIMEOUT_MS)
            html = page.content()
            browser.close()
            return html
    except Exception as exc:
        logger.warning(f"Playwright fallback failed for {url}: {exc}")
        return None


def fetch_from_third_party_api(url: str, max_reviews: int = 200) -> Optional[Dict[str, Any]]:
    """Fetch product & reviews via a configurable third-party API when REVIEW_API_ENABLED=true."""
    if not REVIEW_API_ENABLED or not REVIEW_API_URL or not REVIEW_API_KEY:
        return None

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                REVIEW_API_URL,
                params={"url": url, "limit": max_reviews},
                headers={"Authorization": f"Bearer {REVIEW_API_KEY}", "X-API-Key": REVIEW_API_KEY},
            )
            if resp.status_code != 200:
                logger.warning(f"Third-party review API returned {resp.status_code} for {url}")
                return None
            data = resp.json()
    except Exception as exc:
        logger.warning(f"Third-party review API error for {url}: {exc}")
        return None

    raw_reviews = data.get("reviews") or []
    reviews = []
    for item in raw_reviews[:max_reviews]:
        if isinstance(item, dict):
            norm = normalize_review_dict(item)
            if norm:
                reviews.append(norm)

    if not reviews:
        return None

    product = data.get("product") or {}
    return {
        "product": {
            "title": product.get("title"),
            "brand": product.get("brand"),
            "image": product.get("image"),
            "price": product.get("price"),
            "platform": product.get("platform"),
            "url": url,
        },
        "reviews": deduplicate_reviews(reviews)[:max_reviews],
    }
