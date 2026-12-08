"""Best Buy product and review adapter."""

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


class BestBuyAdapter(BaseAdapter):
    platform_id = "bestbuy"
    platform_name = "Best Buy"
    max_pages = 5

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {
            "title": self.first_text(soup, ["div.sku-title h1", "h1.heading-5", "h1"]),
            "price": self.first_text(soup, ["div.priceView-customer-price span", "[data-testid='customer-price']"]),
            "image": self.first_attr(soup, ["img.primary-image", "img[data-testid='product-image']"], ["src"], base_url=url),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("li.review-item, div.review-item")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("div.ugc-review-body p.pre-white-space, p.pre-white-space, .review-body")
            if not text_el:
                continue
            text = clean_whitespace(text_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one("div.c-ratings-reviews p.visually-hidden, [aria-label*='out of 5']")
            rating_raw = (
                rating_el.get("aria-label") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            rating = parse_rating(rating_raw, default=5.0)

            date_el = card.select_one("time.submission-date, time")
            date = parse_date((date_el.get("title") or date_el.get("datetime") or date_el.get_text(" ", strip=True)) if date_el else None)

            author_el = card.select_one("div.ugc-author strong, span.author-name")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Best Buy Shopper"

            verified = bool(card.select_one("button[data-track='Verified Purchase'], .verified-purchaser-badge"))
            helpful_el = card.select_one("button.helpful-button, span.helpful-count")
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
        if "/site/reviews/" in url:
            p = urlparse(url)
            qs = parse_qs(p.query)
            qs["page"] = [str(page)]
            return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(qs, doseq=True), ""))
        return None
