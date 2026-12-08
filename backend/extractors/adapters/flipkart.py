"""Flipkart product and review adapter."""

import re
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


class FlipkartAdapter(BaseAdapter):
    platform_id = "flipkart"
    platform_name = "Flipkart"
    max_pages = 8

    def _parse_custom_product(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        title = self.first_text(soup, ["span.VU-ZEz", "span.B_NuCI", "h1.yhB1nd", "h1"])
        price = self.first_text(soup, ["div.Nx9bqj.CxhGGd", "div._30jeq3._16Jk6d", "div.Nx9bqj"])
        image = self.first_attr(
            soup,
            ["img.DByuf4", "img._396cs4", "img._2r_T1I"],
            ["src"],
            base_url=url,
        )
        rating_str = self.first_text(soup, ["div.XQDdHH", "div._3LWZlK"])
        return {
            "title": title,
            "brand": None,
            "image": image,
            "price": price,
            "platform_rating": parse_rating(rating_str),
        }

    def parse_reviews(self, soup: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        cards = soup.select(
            "div.cPHDOP div.col.EPCmJX, div._27M-vq, div.col._2wzgFH, div[data-testid='review-card']"
        )
        reviews: List[Dict[str, Any]] = []

        for card in cards:
            text_el = card.select_one("div.ZmyHeo > div > div, div.ZmyHeo, div.t-ZTKy > div > div, div.t-ZTKy")
            if not text_el:
                continue
            raw_text = clean_whitespace(text_el.get_text(" ", strip=True))
            raw_text = re.sub(r"\bREAD MORE$", "", raw_text, flags=re.I).strip()
            if not raw_text:
                continue

            rating_el = card.select_one("div.XQDdHH, div._3LWZlK")
            rating = parse_rating(rating_el.get_text(" ", strip=True) if rating_el else None, default=5.0)

            author_el = card.select_one("p._2NsDsF.AwS1CA, p._2sc7ZR._2V5EHH")
            author = clean_whitespace(author_el.get_text(" ", strip=True)) if author_el else "Flipkart Customer"

            date_els = card.select("p._2NsDsF, p._2sc7ZR")
            date = None
            for de in reversed(date_els):
                d = parse_date(de.get_text(" ", strip=True))
                if d:
                    date = d
                    break

            card_txt = clean_whitespace(card.get_text(" ", strip=True)).lower()
            verified = "certified buyer" in card_txt or "verified" in card_txt

            helpful_el = card.select_one("span.tl9VpF, span._3c3Px5")
            helpful = parse_helpful_votes(helpful_el.get_text(" ", strip=True) if helpful_el else None)

            norm = normalize_review_dict(
                {
                    "text": raw_text,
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
        if soup is not None:
            link = soup.select_one("a[href*='/product-reviews/']")
            if link and link.get("href"):
                parsed_base = urlparse(url)
                href = link["href"]
                target = f"{parsed_base.scheme}://{parsed_base.netloc}{href}" if href.startswith("/") else href
                p = urlparse(target)
                qs = parse_qs(p.query)
                qs["page"] = [str(page)]
                return urlunparse((p.scheme, p.netloc, p.path, "", urlencode(qs, doseq=True), ""))

        if "/p/" in url:
            parsed = urlparse(url)
            review_path = parsed.path.replace("/p/", "/product-reviews/", 1)
            qs = parse_qs(parsed.query)
            qs["page"] = [str(page)]
            return urlunparse((parsed.scheme, parsed.netloc, review_path, "", urlencode(qs, doseq=True), ""))
        return None
