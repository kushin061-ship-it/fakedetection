"""Base adapter interface for platform-specific review extractors."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from extractors.parsing import clean_whitespace, parse_price, parse_rating
from extractors.structured import extract_structured_data


class BaseAdapter(ABC):
    """Abstract base class for platform-specific product & review adapters."""

    platform_id: str = "base"
    platform_name: str = "Base"
    max_pages: int = 5

    @staticmethod
    def first_text(soup: BeautifulSoup, selectors: List[str]) -> Optional[str]:
        for sel in selectors:
            el = soup.select_one(sel)
            if el:
                txt = clean_whitespace(el.get_text(" ", strip=True))
                if txt:
                    return txt
        return None

    @staticmethod
    def first_attr(
        soup: BeautifulSoup,
        selectors: List[str],
        attrs: List[str],
        base_url: Optional[str] = None,
    ) -> Optional[str]:
        for sel in selectors:
            el = soup.select_one(sel)
            if not el:
                continue
            for attr in attrs:
                val = el.get(attr)
                if val and str(val).strip():
                    out = str(val).strip()
                    if base_url and attr in ("src", "href", "data-src"):
                        out = urljoin(base_url, out)
                    return out
        return None

    def parse_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        """Extract product metadata using platform rules merged with structured-data fallback."""
        structured_product, _ = extract_structured_data(soup, url)
        custom = self._parse_custom_product(soup, url)

        merged: Dict[str, Any] = {
            "title": custom.get("title") or structured_product.get("title"),
            "brand": custom.get("brand") or structured_product.get("brand"),
            "image": custom.get("image") or structured_product.get("image"),
            "price": parse_price(custom.get("price")) if custom.get("price") else structured_product.get("price"),
            "platform": self.platform_name,
            "platform_id": self.platform_id,
            "platform_rating": custom.get("platform_rating") or structured_product.get("platform_rating"),
            "url": url,
        }
        return merged

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        return {}

    @abstractmethod
    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        """Extract normalized review dicts from a parsed HTML page."""

    def build_review_page_url(
        self, url: str, page: int, soup: Optional[BeautifulSoup] = None
    ) -> Optional[str]:
        """Return URL for page >= 1 of reviews, or None if pagination is unsupported/finished."""
        return url if page == 1 else None
