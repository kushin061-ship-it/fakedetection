"""Generic structured-data extractor (JSON-LD / schema.org Product, Review, AggregateRating + OpenGraph)."""

import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from extractors.parsing import (
    clean_whitespace,
    deduplicate_reviews,
    normalize_review_dict,
    parse_price,
    parse_rating,
)


def _iter_jsonld_objects(node: Any):
    """Recursively yield dict nodes from JSON-LD payloads (including @graph and lists)."""
    if isinstance(node, list):
        for item in node:
            yield from _iter_jsonld_objects(item)
    elif isinstance(node, dict):
        yield node
        if "@graph" in node:
            yield from _iter_jsonld_objects(node["@graph"])
        if "mainEntity" in node:
            yield from _iter_jsonld_objects(node["mainEntity"])


def _has_type(obj: Dict[str, Any], target: str) -> bool:
    raw_type = obj.get("@type")
    if isinstance(raw_type, list):
        return any(str(t).lower().endswith(target.lower()) for t in raw_type)
    if isinstance(raw_type, str):
        return raw_type.lower().endswith(target.lower())
    return False


def _extract_image(raw_img: Any, base_url: str) -> Optional[str]:
    if isinstance(raw_img, list) and raw_img:
        return _extract_image(raw_img[0], base_url)
    if isinstance(raw_img, dict):
        raw_img = raw_img.get("url") or raw_img.get("contentUrl")
    if isinstance(raw_img, str) and raw_img.strip():
        return urljoin(base_url, raw_img.strip())
    return None


def _extract_brand(raw_brand: Any) -> Optional[str]:
    if isinstance(raw_brand, dict):
        return clean_whitespace(raw_brand.get("name")) or None
    if isinstance(raw_brand, list) and raw_brand:
        return _extract_brand(raw_brand[0])
    if isinstance(raw_brand, str):
        return clean_whitespace(raw_brand) or None
    return None


def _extract_price(offers: Any) -> Optional[str]:
    if isinstance(offers, list) and offers:
        return _extract_price(offers[0])
    if isinstance(offers, dict):
        price = offers.get("price") or offers.get("lowPrice") or offers.get("highPrice")
        currency = offers.get("priceCurrency", "")
        if price is not None:
            sym_map = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}
            sym = sym_map.get(str(currency).upper(), "")
            if sym:
                return f"{sym}{price}"
            return f"{price} {currency}".strip()
    return None


def _review_from_jsonld(rev: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    body = rev.get("reviewBody") or rev.get("description") or rev.get("name")
    if not body:
        return None
    rating_obj = rev.get("reviewRating") or {}
    if isinstance(rating_obj, dict):
        rating = rating_obj.get("ratingValue")
    else:
        rating = rating_obj

    author_obj = rev.get("author")
    if isinstance(author_obj, dict):
        author = author_obj.get("name")
    elif isinstance(author_obj, list) and author_obj:
        first = author_obj[0]
        author = first.get("name") if isinstance(first, dict) else str(first)
    else:
        author = author_obj

    return normalize_review_dict(
        {
            "text": body,
            "rating": parse_rating(rating, default=5.0),
            "date": rev.get("datePublished") or rev.get("dateCreated"),
            "author": author,
            "verified": bool(rev.get("verifiedPurchase") or False),
            "helpful_votes": rev.get("upvoteCount") or 0,
        }
    )


def extract_opengraph_product(soup: BeautifulSoup, url: str) -> Dict[str, Any]:
    """Extract fallback product metadata from OpenGraph / standard HTML meta tags."""
    def _meta(prop: str, attr: str = "property") -> Optional[str]:
        tag = soup.find("meta", attrs={attr: prop})
        if tag and tag.get("content"):
            return clean_whitespace(tag["content"])
        return None

    title = _meta("og:title") or _meta("twitter:title", "name")
    if not title and soup.title and soup.title.string:
        title = clean_whitespace(soup.title.string)

    image = _meta("og:image") or _meta("twitter:image", "name")
    if image:
        image = urljoin(url, image)

    brand = _meta("product:brand") or _meta("og:site_name")
    price_amt = _meta("product:price:amount") or _meta("og:price:amount")
    price_cur = _meta("product:price:currency") or _meta("og:price:currency") or ""
    price = None
    if price_amt:
        sym = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}.get(price_cur.upper(), "")
        price = f"{sym}{price_amt}" if sym else f"{price_amt} {price_cur}".strip()

    return {
        "title": title,
        "brand": brand,
        "image": image,
        "price": parse_price(price) if price else None,
    }


def extract_structured_data(
    soup: BeautifulSoup, url: str
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Extract product metadata and reviews from JSON-LD, microdata, and OpenGraph tags."""
    product: Dict[str, Any] = {
        "title": None,
        "brand": None,
        "image": None,
        "price": None,
        "platform_rating": None,
    }
    reviews: List[Dict[str, Any]] = []

    # 1. JSON-LD <script type="application/ld+json">
    for script in soup.find_all("script", attrs={"type": lambda v: v and "ld+json" in v.lower()}):
        raw_json = script.string or script.get_text()
        if not raw_json or not raw_json.strip():
            continue
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError:
            continue

        for obj in _iter_jsonld_objects(data):
            if _has_type(obj, "Product"):
                product["title"] = product["title"] or clean_whitespace(obj.get("name")) or None
                product["brand"] = product["brand"] or _extract_brand(obj.get("brand"))
                product["image"] = product["image"] or _extract_image(obj.get("image"), url)
                product["price"] = product["price"] or _extract_price(obj.get("offers"))

                agg = obj.get("aggregateRating")
                if isinstance(agg, dict) and product["platform_rating"] is None:
                    product["platform_rating"] = parse_rating(agg.get("ratingValue"))

                raw_reviews = obj.get("review") or []
                if isinstance(raw_reviews, dict):
                    raw_reviews = [raw_reviews]
                for rev in raw_reviews:
                    if isinstance(rev, dict):
                        norm = _review_from_jsonld(rev)
                        if norm:
                            reviews.append(norm)

            elif _has_type(obj, "Review"):
                norm = _review_from_jsonld(obj)
                if norm:
                    reviews.append(norm)

            elif _has_type(obj, "AggregateRating") and product["platform_rating"] is None:
                product["platform_rating"] = parse_rating(obj.get("ratingValue"))

    # 2. Microdata fallback ([itemprop="review"])
    if not reviews:
        for node in soup.select('[itemprop="review"], [itemtype*="schema.org/Review"]'):
            body_el = node.select_one('[itemprop="reviewBody"], [itemprop="description"]')
            text = clean_whitespace(body_el.get_text(" ", strip=True)) if body_el else clean_whitespace(node.get_text(" ", strip=True))
            rating_el = node.select_one('[itemprop="ratingValue"]')
            rating_raw = (rating_el.get("content") or rating_el.get_text(" ", strip=True)) if rating_el else None
            author_el = node.select_one('[itemprop="author"] [itemprop="name"], [itemprop="author"]')
            date_el = node.select_one('[itemprop="datePublished"]')
            date_raw = (date_el.get("content") or date_el.get("datetime") or date_el.get_text(" ", strip=True)) if date_el else None

            norm = normalize_review_dict(
                {
                    "text": text,
                    "rating": parse_rating(rating_raw, default=5.0),
                    "date": date_raw,
                    "author": author_el.get_text(" ", strip=True) if author_el else "Anonymous",
                    "verified": False,
                    "helpful_votes": 0,
                }
            )
            if norm:
                reviews.append(norm)

    # 3. Fill missing product metadata from OpenGraph / title
    og = extract_opengraph_product(soup, url)
    for k in ("title", "brand", "image", "price"):
        if not product.get(k) and og.get(k):
            product[k] = og[k]

    return product, deduplicate_reviews(reviews)
