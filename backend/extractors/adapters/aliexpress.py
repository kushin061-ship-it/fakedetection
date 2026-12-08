"""AliExpress product and review adapter."""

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


class AliExpressAdapter(BaseAdapter):
    platform_id = "aliexpress"
    platform_name = "AliExpress"
    max_pages = 3

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["h1[data-pl='product-title']", "h1.product-title-text", "h1"]),
            "price": self.first_text(soup, ["div.product-price-current", "span.price--currentPriceText--V8_y_b5"]),
            "image": self.first_attr(soup, ["img.magnifier-image", "div.image-view-magnifier-wrap img"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div.feedback-item, div[class*='list--itemBox'], div.ae-evaluate-item")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("dt.buyer-feedback, div[class*='itemReview'], p.review-content")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one(".star-view, [class*='star'], [aria-label*='star']")
            rating_raw = (
                rating_el.get("aria-label") or rating_el.get("style") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            rating = parse_rating(rating_raw, default=5.0)
            if rating_el and rating_el.get("style") and "width:" in rating_el.get("style", ""):
                # AliExpress sometimes uses width: 80% for 4 stars
                import re
                m = re.search(r"width:\s*(\d+(?:\.\d+)?)%", rating_el["style"])
                if m:
                    rating = round(max(1.0, min(5.0, (float(m.group(1)) / 100.0) * 5.0)), 2)

            date_el = card.select_one(".feedback-time, div[class*='info'] time, span.review-time")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            author_el = card.select_one(".user-name, div[class*='userName']")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "AliExpress Shopper"

            helpful_el = card.select_one(".thf-digg-num, [class*='helpful']")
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
