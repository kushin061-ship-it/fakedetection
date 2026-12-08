"""Myntra product and review adapter."""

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


class MyntraAdapter(BaseAdapter):
    platform_id = "myntra"
    platform_name = "Myntra"
    max_pages = 3

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "brand": self.first_text(soup, ["h1.pdp-title"]),
            "title": self.first_text(soup, ["h1.pdp-name", "h1"]),
            "price": self.first_text(soup, ["span.pdp-price strong", "span.pdp-price"]),
            "image": self.first_attr(soup, ["div.image-grid-image", "img.image-grid-image"], ["src", "style"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div.user-review-userReviewWrapper, div[class*='userReviewWrapper']")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("div.user-review-reviewTextWrapper, [class*='reviewTextWrapper']")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("span.user-review-starRating, [class*='starRating']")
            rating = parse_rating(rating_el.get_text(" ", strip=True) if rating_el else None, default=5.0)

            info_spans = card.select("div.user-review-left span")
            author = clean_whitespace(info_spans[0].get_text(" ", strip=True)) if info_spans else "Myntra Customer"
            date = None
            for sp in info_spans:
                d = parse_date(sp.get_text(" ", strip=True))
                if d:
                    date = d
                    break

            helpful_el = card.select_one("div.user-review-thumbsUp span, [class*='thumbsUp']")
            helpful = parse_helpful_votes(helpful_el.get_text(" ", strip=True) if helpful_el else None)

            norm = normalize_review_dict(
                {
                    "text": text,
                    "rating": rating,
                    "date": date,
                    "author": author,
                    "verified": True,
                    "helpful_votes": helpful,
                }
            )
            if norm:
                reviews.append(norm)

        return deduplicate_reviews(reviews)
