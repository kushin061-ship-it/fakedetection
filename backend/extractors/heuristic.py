"""Generic DOM heuristic review extractor using BeautifulSoup."""

import re
from collections import Counter
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup, Tag

from extractors.parsing import (
    clean_whitespace,
    deduplicate_reviews,
    normalize_review_dict,
    parse_date,
    parse_helpful_votes,
    parse_rating,
)

_STAR_PATTERN = re.compile(
    r"([1-5](?:\.\d+)?\s*(?:/|out of)\s*5|★{1,5}|\b[1-5](?:\.\d+)?\s*stars?\b)",
    re.IGNORECASE,
)
_DATE_HINT_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4})"
)
_REVIEW_CLASS_HINTS = ("review", "comment", "feedback", "testimonial", "rating-item", "ugc")


def _extract_block_rating(block: Tag) -> Optional[float]:
    # Check aria-label / title / data-rating attributes first
    for el in block.find_all(True):
        for attr in ("aria-label", "title", "data-rating", "data-score", "data-stars"):
            val = el.get(attr)
            if val:
                parsed = parse_rating(val)
                if parsed is not None:
                    return parsed

    # Check explicit rating classes or text
    for el in block.select('[class*="rating"], [class*="star"], [class*="score"]'):
        parsed = parse_rating(el.get_text(" ", strip=True))
        if parsed is not None:
            return parsed

    match = _STAR_PATTERN.search(block.get_text(" ", strip=True))
    if match:
        return parse_rating(match.group(1))
    return None


def _extract_block_text(block: Tag) -> str:
    # Prefer elements whose class/role hints at review body
    for sel in (
        '[class*="review-text"]',
        '[class*="review-body"]',
        '[class*="reviewText"]',
        '[class*="comment"]',
        '[class*="body"]',
        '[class*="content"]',
        "p",
    ):
        candidates = [
            clean_whitespace(el.get_text(" ", strip=True))
            for el in block.select(sel)
        ]
        long_candidates = [c for c in candidates if len(c) >= 20]
        if long_candidates:
            return max(long_candidates, key=len)

    # Otherwise gather meaningful text chunks inside the block excluding short badges
    chunks = [
        clean_whitespace(t)
        for t in block.stripped_strings
        if len(clean_whitespace(t)) >= 15
    ]
    if chunks:
        return max(chunks, key=len)
    return ""


def _extract_block_author(block: Tag) -> str:
    for sel in ('[class*="author"]', '[class*="reviewer"]', '[class*="user"]', '[class*="name"]'):
        el = block.select_one(sel)
        if el:
            txt = clean_whitespace(el.get_text(" ", strip=True))
            if 2 <= len(txt) <= 50:
                return txt
    return "Anonymous"


def _extract_block_date(block: Tag) -> Optional[str]:
    time_el = block.find("time")
    if time_el:
        d = parse_date(time_el.get("datetime") or time_el.get_text(" ", strip=True))
        if d:
            return d

    for sel in ('[class*="date"]', '[class*="time"]'):
        el = block.select_one(sel)
        if el:
            d = parse_date(el.get_text(" ", strip=True))
            if d:
                return d

    match = _DATE_HINT_PATTERN.search(block.get_text(" ", strip=True))
    if match:
        return parse_date(match.group(1))
    return None


def _looks_like_review_block(block: Tag) -> bool:
    text = clean_whitespace(block.get_text(" ", strip=True))
    if len(text) < 25 or len(text) > 5000:
        return False

    has_star = _extract_block_rating(block) is not None
    has_date = _extract_block_date(block) is not None
    classes = " ".join(block.get("class") or []).lower()
    has_class_hint = any(h in classes for h in _REVIEW_CLASS_HINTS)

    # Require at least rating + enough text, or review-class hint + date/rating
    return (has_star and len(text) >= 30) or (has_class_hint and (has_star or has_date))


def extract_heuristic_reviews(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    """Detect repeated review-like DOM clusters and extract normalized reviews."""
    # Remove noise tags
    for noisy in soup.select("script, style, noscript, svg, nav, footer, header"):
        noisy.decompose()

    # Strategy 1: direct review-hint containers (by class, id, or data-* attributes)
    hinted_blocks: List[Tag] = []
    for tag in soup.find_all(["div", "li", "article", "section"]):
        classes = " ".join(tag.get("class") or []).lower()
        tag_id = (tag.get("id") or "").lower()
        data_vals = " ".join(
            str(v).lower()
            for k, v in (tag.attrs or {}).items()
            if k.startswith("data-") and isinstance(v, str)
        )
        if any(h in classes or h in tag_id or h in data_vals for h in _REVIEW_CLASS_HINTS):
            # Skip outer wrapper containers that enclose full child review cards
            nested_cards = [
                desc
                for desc in tag.find_all(["div", "li", "article", "section"])
                if desc is not tag and _looks_like_review_block(desc)
            ]
            nested_stars = tag.select('[aria-label*="out of 5"], [class*="rating"], [class*="star"]')
            if len(nested_cards) == 0 and len(nested_stars) <= 2 and _looks_like_review_block(tag):
                hinted_blocks.append(tag)

    # Strategy 2: repeated sibling groups sharing tag + class signature
    repeated_blocks: List[Tag] = []
    if len(hinted_blocks) < 2:
        for parent in soup.find_all(["div", "ul", "ol", "section"]):
            children = [c for c in parent.find_all(recursive=False) if isinstance(c, Tag)]
            if len(children) < 2:
                continue
            sigs = Counter((c.name, tuple(sorted(c.get("class") or []))) for c in children)
            most_common_sig, count = sigs.most_common(1)[0]
            if count >= 2:
                group = [
                    c
                    for c in children
                    if (c.name, tuple(sorted(c.get("class") or []))) == most_common_sig
                    and _looks_like_review_block(c)
                ]
                if len(group) >= 2 and len(group) > len(repeated_blocks):
                    repeated_blocks = group

    chosen = hinted_blocks if len(hinted_blocks) >= len(repeated_blocks) else repeated_blocks
    reviews: List[Dict[str, Any]] = []
    for block in chosen:
        body = _extract_block_text(block)
        if not body:
            continue
        rating = _extract_block_rating(block) or 5.0
        date = _extract_block_date(block)
        author = _extract_block_author(block)
        block_lower = clean_whitespace(block.get_text(" ", strip=True)).lower()
        verified = any(v in block_lower for v in ("verified purchase", "verified buyer", "certified buyer"))
        helpful_el = block.select_one('[class*="helpful"], [class*="vote"]')
        helpful = parse_helpful_votes(helpful_el.get_text(" ", strip=True)) if helpful_el else 0

        norm = normalize_review_dict(
            {
                "text": body,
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
