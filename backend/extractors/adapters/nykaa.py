"""Nykaa product and review adapter."""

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


class NykaaAdapter(BaseAdapter):
    platform_id = "nykaa"
    platform_name = "Nykaa"
    max_pages = 3

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["h1.css-1gc4x7i", "h1"]),
            "price": self.first_text(soup, ["span.css-1jczs19", "span[class*='price']"]),
            "image": self.first_attr(soup, ["div.css-16z3b2x img", "main img"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("section.css-1k6h1w7, div.nykaa-review-card, div[class*='review-card']")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("p.css-1n0nrdk, div.review-description, p")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("span.css-1o0q5c, [class*='rating']")
            rating = parse_rating(rating_el.get_text(" ", strip=True) if rating_el else None, default=5.0)

            author_el = card.select_one("span.css-1v2q6q, .reviewer-name")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Nykaa Customer"

            date_el = card.select_one("span.css-1o6k7d, .review-date, time")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            verified = "verified buyer" in clean_whitespace(card.get_text(" ", strip=True)).lower()
            helpful_el = card.select_one(".helpful-count")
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
