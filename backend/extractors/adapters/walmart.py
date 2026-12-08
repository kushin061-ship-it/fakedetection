"""Walmart product and review adapter."""

from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup

from extractors.adapters.base import BaseAdapter
from extractors.parsing import (
    clean_whitespace,
    deduplicate_reviews,
    normalize_review_dict,
    parse_date,
    parse_helpful_votes,
    parse_rating,
)


class WalmartAdapter(BaseAdapter):
    platform_id = "walmart"
    platform_name = "Walmart"
    max_pages = 5

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["h1[itemprop='name']", "h1#main-title", "h1"]),
            "brand": self.first_text(soup, ["a[data-testid='product-brand']", "[itemprop='brand']"]),
            "price": self.first_text(soup, ["span[itemprop='price']", "span[data-testid='price-wrap']"]),
            "image": self.first_attr(soup, ["img[data-testid='hero-image']", "img.prod-hero-image"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div[data-testid='review-card'], li.review-card, div.customer-review")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("[data-testid='review-text'], .review-text, p")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("[aria-label*='out of 5'], .stars-container, [data-testid='review-stars']")
            rating_raw = (
                rating_el.get("aria-label") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            rating = parse_rating(rating_raw, default=5.0)

            date_el = card.select_one("[data-testid='review-date'], .review-date")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            author_el = card.select_one("[data-testid='review-author'], .review-author")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Walmart Customer"

            verified = "verified purchase" in clean_whitespace(card.get_text(" ", strip=True)).lower()
            helpful_el = card.select_one("[data-testid='helpful-count'], .helpful-count")
            helpful = parse_helpful_votes(helpful_el.get_text(" ", strip=True) if helpful_el else None)

            norm = normalize_review_dict(
                {
                    "text": text,
                    "rating": rating,
                    "date": date,
                    "author": author,
                    "verified": verified,
                    "helpful_votes": helpful,
                }
            )
            if norm:
                reviews.append(norm)

        return deduplicate_reviews(reviews)

    def build_review_page_url(
        self, url: str, page: int, soup: Optional[BeautifulSoup] = None
    ) -> Optional[str]:
        if page == 1:
            return url
        if "/reviews/product/" in url:
            p = urlparse(url)
            qs = parse_qs(p.query)
            qs["page"] = [str(page)]
            return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(qs, doseq=True), ""))
        return None
