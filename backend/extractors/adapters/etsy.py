"""Etsy product and review adapter."""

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


class EtsyAdapter(BaseAdapter):
    platform_id = "etsy"
    platform_name = "Etsy"
    max_pages = 3

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["h1[data-buy-box-listing-title]", "h1"]),
            "price": self.first_text(soup, ["div[data-buy-box-region='price'] p.wt-text-title-larger", "p.wt-text-title-larger"]),
            "image": self.first_attr(soup, ["img.listing-page-image", "ul.carousel-pane-list img"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div[data-review-region], div.review-card, li[data-review-id]")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("p[id^='review-preview-toggle-'], p.wt-text-body-01, div.review-text")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("input[name='rating'], span.wt-screen-reader-only, [aria-label*='out of 5']")
            rating_raw = (
                rating_el.get("value") or rating_el.get("aria-label") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            rating = parse_rating(rating_raw, default=5.0)

            date_el = card.select_one("p.wt-text-caption, time")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            author_el = card.select_one("p.wt-text-caption a, a[href*='/people/']")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Etsy Buyer"

            helpful_el = card.select_one(".review-helpful-count")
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
