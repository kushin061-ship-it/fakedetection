"""Meesho product and review adapter."""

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


class MeeshoAdapter(BaseAdapter):
    platform_id = "meesho"
    platform_name = "Meesho"
    max_pages = 3

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["span[class*='ProductTitle']", "h1"]),
            "price": self.first_text(soup, ["h4[class*='Price']", "span[class*='Price']"]),
            "image": self.first_attr(soup, ["img[class*='ProductImage']", "main img"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div[class*='ReviewCard'], div[data-testid='review-card'], div.meesho-review")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("span[class*='Comment'], p[class*='review-text'], p")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("span[class*='Rating'], div[class*='rating']")
            rating = parse_rating(rating_el.get_text(" ", strip=True) if rating_el else None, default=5.0)

            author_el = card.select_one("span[class*='Author'], span[class*='UserName']")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Meesho Buyer"

            date_el = card.select_one("span[class*='Date'], time")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            helpful_el = card.select_one("span[class*='Helpful']")
            helpful = parse_helpful_votes(helpful_el.get_text(" ", strip=True) if helpful_el else None)

            norm = normalize_review_dict(
                {
                    "text": text,
                    "rating": rating,
                    "date": date,
                    "author": author,
                    "verified": "verified" in clean_whitespace(card.get_text(" ", strip=True)).lower(),
                    "helpful_votes": helpful,
                }
            )
            if norm:
                reviews.append(norm)

        return deduplicate_reviews(reviews)
