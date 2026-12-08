"""eBay product and review adapter."""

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


class EbayAdapter(BaseAdapter):
    platform_id = "ebay"
    platform_name = "eBay"
    max_pages = 5

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["h1.x-item-title__mainTitle", "h1.product-title", "h1"]),
            "price": self.first_text(soup, [".x-price-primary span.ux-textspans", ".display-price", "#prcIsum"]),
            "image": self.first_attr(soup, [".ux-image-carousel-item img", "img#icImg"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("div.ebay-review-section, div.review-item-content, li.fdbk-container__details__card")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one(
                "p.review-item-content, .fdbk-container__details__comment span, [itemprop='reviewBody']"
            )
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("div.ebay-star-rating, span.star-rating, [aria-label*='star']")
            rating_raw = (
                rating_el.get("aria-label") or rating_el.get("title") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            rating = parse_rating(rating_raw, default=5.0)

            date_el = card.select_one("span.review-item-date, .fdbk-container__details__time")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            author_el = card.select_one("a.review-item-author, .fdbk-container__details__info__username")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "eBay Buyer"

            verified = "verified purchase" in clean_whitespace(card.get_text(" ", strip=True)).lower()
            helpful_el = card.select_one(".review-item-helpful-votes, .positive-h-c")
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
        if "/urw/" in url:
            p = urlparse(url)
            qs = parse_qs(p.query)
            qs["pgn"] = [str(page)]
            return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(qs, doseq=True), ""))
        return None
