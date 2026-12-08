"""Amazon adapter supporting all regional Amazon domains (.com, .in, .co.uk, .de, etc.)."""

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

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

_ASIN_REGEX = re.compile(r"/(?:dp|gp/product|product-reviews)/([A-Z0-9]{10})(?:[/?#]|$)", re.I)


class AmazonAdapter(BaseAdapter):
    platform_id = "amazon"
    platform_name = "Amazon"
    max_pages = 8

    @staticmethod
    def extract_asin(url: str) -> Optional[str]:
        m = _ASIN_REGEX.search(url)
        return m.group(1).upper() if m else None

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        title = self.first_text(soup, ["#productTitle", "h1#title", "a[data-hook='product-link']"])
        brand = self.first_text(soup, ["#bylineInfo", "a#bylineInfo", "tr.po-brand td.a-span9"])
        if brand:
            brand = re.sub(r"^(?:Visit the\s+|Brand:\s*)", "", brand, flags=re.I)
            brand = re.sub(r"\s+Store$", "", brand, flags=re.I).strip()

        image = self.first_attr(
            soup,
            ["#landingImage", "#imgBlkFront", "img[data-hook='cr-product-image']"],
            ["data-old-hires", "src"],
            base_url=url,
        )
        price = self.first_text(
            soup,
            [
                "span.a-price span.a-offscreen",
                "#priceblock_ourprice",
                "#priceblock_dealprice",
                ".apexPriceToPay span.a-offscreen",
            ],
        )
        rating_str = self.first_text(soup, ["span[data-hook='rating-out-of-text']", "#acrPopover"])
        return {
            "title": title,
            "brand": brand,
            "image": image,
            "price": price,
            "platform_rating": parse_rating(rating_str),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select("[data-hook='review'], div.review, li[data-hook='review']")
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            body_el = card.select_one("[data-hook='review-body'] span, [data-hook='review-body']")
            if not body_el:
                continue
            text = clean_whitespace(body_el.get_text(" ", strip=True))
            if not text:
                continue

            rating_el = card.select_one(
                "[data-hook='review-star-rating'] span.a-icon-alt, "
                "[data-hook='cmps-review-star-rating'] span.a-icon-alt, "
                "i[data-hook='review-star-rating']"
            )
            rating = parse_rating(rating_el.get_text(" ", strip=True) if rating_el else None, default=5.0)

            date_el = card.select_one("[data-hook='review-date']")
            date = parse_date(date_el.get_text(" ", strip=True) if date_el else None)

            author_el = card.select_one(".a-profile-name")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Amazon Customer"

            verified = bool(card.select_one("[data-hook='avp-badge'], [data-hook='avp-badge-linkless']"))
            helpful_el = card.select_one("[data-hook='helpful-vote-statement']")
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
        asin = self.extract_asin(url)
        if not asin:
            return None
        parsed = urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}/product-reviews/{asin}/?reviewerType=all_reviews&pageNumber={page}"
