"""Target product and review adapter."""

from typing import Any, Dict, List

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


class TargetAdapter(BaseAdapter):
    platform_id = "target"
    platform_name = "Target"
    max_pages = 3

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["h1[data-test='product-title']", "h1#pdp-product-title-id", "h1"]),
            "price": self.first_text(soup, ["span[data-test='product-price']"]),
            "image": self.first_attr(soup, ["div[data-test='product-image'] img", "picture img"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div[data-test='review-card'], div.review-card")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("div[data-test='review-card--text'], p")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("span[data-test='ratings'] span, [aria-label*='out of 5']")
            rating_raw = (
                rating_el.get("aria-label") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            rating = parse_rating(rating_raw, default=5.0)

            date_el = card.select_one("span[data-test='review-card--reviewTime'], time")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            author_el = card.select_one("span[data-test='review-card--username']")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Target Guest"

            verified = bool(card.select_one("[data-test='review-card--verified-purchaser']")) or (
                "verified purchaser" in clean_whitespace(card.get_text(" ", strip=True)).lower()
            )
            helpful_el = card.select_one("[data-test='review-card--helpful-count']")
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
