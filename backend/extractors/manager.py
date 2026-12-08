"""Platform-agnostic review extraction orchestrator."""

import logging
from typing import Any, Dict, List, Optional

import httpx

from app.config import MAX_REVIEWS_DEFAULT
from extractors.adapters import get_adapter
from extractors.cache import extraction_cache
from extractors.exceptions import ExtractionBlockedError, ExtractionError, NoReviewsFoundError
from extractors.heuristic import extract_heuristic_reviews
from extractors.http_client import create_http_client, fetch_html, is_blocked_response
from extractors.optional_providers import (
    fetch_from_third_party_api,
    fetch_html_with_playwright,
)
from extractors.parsing import deduplicate_reviews, make_soup
from extractors.structured import extract_structured_data
from extractors.url_utils import (
    detect_platform,
    get_platform_display_name,
    normalize_url,
    resolve_redirects,
    validate_url,
)

logger = logging.getLogger("extractors.manager")


def _build_product_payload(
    raw_product: Dict[str, Any],
    platform_id: str,
    normalized_url: str,
) -> Dict[str, Any]:
    return {
        "title": raw_product.get("title") or "Product Review Analysis",
        "brand": raw_product.get("brand"),
        "image": raw_product.get("image"),
        "price": raw_product.get("price"),
        "platform": raw_product.get("platform") or get_platform_display_name(platform_id, normalized_url),
        "platform_id": platform_id,
        "platform_rating": raw_product.get("platform_rating"),
        "url": normalized_url,
    }


def _extract_from_html_fallbacks(
    html: str,
    url: str,
    platform_id: str,
) -> tuple[Dict[str, Any], List[Dict[str, Any]], str]:
    """Run generic priority chain (JSON-LD -> Heuristic DOM) on raw HTML."""
    soup = make_soup(html)
    struct_product, struct_reviews = extract_structured_data(soup, url)
    if struct_reviews:
        return struct_product, struct_reviews, "structured_data"

    heur_reviews = extract_heuristic_reviews(make_soup(html))
    if heur_reviews:
        return struct_product, heur_reviews, "heuristic_dom"

    return struct_product, [], "none"


def fetch_reviews(
    url: str,
    max_reviews: Optional[int] = None,
    use_cache: bool = True,
    http_client: Optional[httpx.Client] = None,
    delay_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Fetch product metadata and customer reviews from any online product URL.

    Priority order:
      1. Dedicated platform adapter (with pagination up to `max_reviews`)
      2. Generic structured-data extractor (JSON-LD / schema.org / OpenGraph)
      3. Generic BeautifulSoup DOM heuristic extractor
      4. Optional Playwright / third-party review API (when explicitly enabled via env vars)
    """
    limit = max_reviews if max_reviews is not None else MAX_REVIEWS_DEFAULT
    validated = validate_url(url)

    owns_client = http_client is None
    client = http_client or create_http_client()

    try:
        resolved = resolve_redirects(validated, http_client=client)
        normalized = normalize_url(resolved)
        platform_id = detect_platform(normalized)

        # Check TTL cache first
        if use_cache:
            cached = extraction_cache.get(normalized, limit)
            if cached is not None:
                cached["cached"] = True
                return cached

        adapter = get_adapter(platform_id)
        all_reviews: List[Dict[str, Any]] = []
        product_meta: Dict[str, Any] = {}
        method = "none"

        # 1. Fetch primary page via HTTP (detect blocks without bypassing)
        try:
            first_html = fetch_html(client, normalized, delay_seconds=delay_seconds, is_paginated=False)
        except ExtractionBlockedError:
            # Optional third-party API if explicitly configured (still never bypasses CAPTCHAs locally)
            api_res = fetch_from_third_party_api(normalized, max_reviews=limit)
            if api_res and api_res.get("reviews"):
                payload = {
                    "product": _build_product_payload(api_res["product"], platform_id, normalized),
                    "reviews": api_res["reviews"][:limit],
                    "extraction_method": "third_party_api",
                    "cached": False,
                }
                if use_cache:
                    extraction_cache.set(normalized, limit, payload)
                return payload
            raise

        first_soup = make_soup(first_html)

        # Priority (a): Dedicated platform adapter
        if adapter is not None:
            product_meta = adapter.parse_product(first_soup, normalized)
            page_reviews = adapter.parse_reviews(first_soup, normalized)
            if page_reviews:
                all_reviews.extend(page_reviews)
                method = f"adapter:{adapter.platform_id}"

                # Paginate while under `limit`
                for page in range(2, adapter.max_pages + 1):
                    if len(all_reviews) >= limit:
                        break
                    next_url = adapter.build_review_page_url(normalized, page, soup=first_soup)
                    if not next_url or next_url == normalized:
                        break
                    try:
                        page_html = fetch_html(
                            client,
                            next_url,
                            delay_seconds=delay_seconds,
                            is_paginated=True,
                        )
                    except ExtractionError:
                        # Stop pagination gracefully if later pages block/fail, keep collected reviews
                        break
                    page_soup = make_soup(page_html)
                    more_reviews = adapter.parse_reviews(page_soup, next_url)
                    if not more_reviews:
                        break
                    prev_count = len(all_reviews)
                    all_reviews = deduplicate_reviews(all_reviews + more_reviews)
                    if len(all_reviews) == prev_count:
                        break

        # Priority (b) & (c): Structured data -> Heuristic DOM on first_html
        if not all_reviews:
            fb_product, fb_reviews, fb_method = _extract_from_html_fallbacks(
                first_html, normalized, platform_id
            )
            if not product_meta:
                product_meta = fb_product
            else:
                for k, v in fb_product.items():
                    if not product_meta.get(k) and v:
                        product_meta[k] = v
            if fb_reviews:
                all_reviews = fb_reviews
                method = fb_method

        # Priority (d): Optional Playwright JS render -> re-run adapter/structured/heuristic
        if not all_reviews:
            pw_html = fetch_html_with_playwright(normalized)
            if pw_html and not is_blocked_response(200, pw_html):
                pw_soup = make_soup(pw_html)
                if adapter is not None:
                    pw_reviews = adapter.parse_reviews(pw_soup, normalized)
                    if pw_reviews:
                        all_reviews = pw_reviews
                        method = f"playwright+adapter:{adapter.platform_id}"
                        product_meta = product_meta or adapter.parse_product(pw_soup, normalized)
                if not all_reviews:
                    fb_product, fb_reviews, fb_method = _extract_from_html_fallbacks(
                        pw_html, normalized, platform_id
                    )
                    product_meta = product_meta or fb_product
                    if fb_reviews:
                        all_reviews = fb_reviews
                        method = f"playwright+{fb_method}"

        # Optional third-party review API as final fallback if configured
        if not all_reviews:
            api_res = fetch_from_third_party_api(normalized, max_reviews=limit)
            if api_res and api_res.get("reviews"):
                all_reviews = api_res["reviews"]
                product_meta = product_meta or api_res.get("product", {})
                method = "third_party_api"

        all_reviews = deduplicate_reviews(all_reviews)[:limit]
        if not all_reviews:
            raise NoReviewsFoundError()

        payload = {
            "product": _build_product_payload(product_meta, platform_id, normalized),
            "reviews": all_reviews,
            "extraction_method": method,
            "cached": False,
        }

        if use_cache:
            extraction_cache.set(normalized, limit, payload)

        return payload
    finally:
        if owns_client:
            client.close()
