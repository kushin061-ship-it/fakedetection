"""Shared HTML parsing and normalization helpers for all review extractors."""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup


def make_soup(html: str) -> BeautifulSoup:
    """Parse HTML using lxml when available, falling back to stdlib html.parser."""
    try:
        return BeautifulSoup(html or "", "lxml")
    except Exception:
        return BeautifulSoup(html or "", "html.parser")


def clean_whitespace(text: Optional[str]) -> str:
    """Collapse excessive whitespace and strip surrounding spaces."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()


def parse_rating(raw: Any, default: Optional[float] = None) -> Optional[float]:
    """Extract a 1.0–5.0 star rating from numbers or strings like '4.5 out of 5 stars'."""
    if raw is None:
        return default
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = float(raw)
        return round(min(5.0, max(1.0, val)), 2) if val > 0 else default

    text = clean_whitespace(str(raw))
    if not text:
        return default

    # Match patterns like "4.5 out of 5", "4/5", "5 stars", or leading float
    match = re.search(r"([1-5](?:\.\d+)?)\s*(?:/|out of)\s*5", text, re.IGNORECASE)
    if not match:
        match = re.search(r"\b([1-5](?:\.\d+)?)\b", text)
    if match:
        val = float(match.group(1))
        return round(min(5.0, max(1.0, val)), 2)

    # Count star glyphs (★) if no digit present
    filled_stars = text.count("★")
    if 1 <= filled_stars <= 5:
        return float(filled_stars)

    return default


def parse_helpful_votes(raw: Any) -> int:
    """Extract an integer helpful-vote count from strings like '14 people found this helpful'."""
    if raw is None:
        return 0
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return max(0, int(raw))
    text = clean_whitespace(str(raw)).lower()
    if not text:
        return 0
    if "one person" in text:
        return 1
    match = re.search(r"(\d[\d,]*)", text)
    if match:
        return int(match.group(1).replace(",", ""))
    return 0


_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%b, %Y",
    "%B %Y",
)


def parse_date(raw: Any) -> Optional[str]:
    """Parse common review date formats into YYYY-MM-DD when possible."""
    if not raw:
        return None
    text = clean_whitespace(str(raw))
    if not text:
        return None

    # Strip prefix like "Reviewed in India on " or "Verified Purchase · "
    if " on " in text:
        text = text.split(" on ", 1)[-1].strip()

    # ISO datetime prefix
    iso_match = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    if iso_match:
        return iso_match.group(1)

    # Extract date substring like "October 12, 2024" or "12 Oct 2024" or "12/10/2024"
    date_match = re.search(
        r"([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|[A-Za-z]+,?\s+\d{4})",
        text,
    )
    candidate = date_match.group(1).replace(",", ", ").replace("  ", " ") if date_match else text
    candidate = re.sub(r"\s+", " ", candidate).strip()

    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(candidate, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    return None


def parse_price(raw: Any) -> Optional[str]:
    """Normalize a price string (preserving currency symbol if present)."""
    if raw is None:
        return None
    text = clean_whitespace(str(raw))
    if not text:
        return None
    match = re.search(r"([₹$€£¥]\s?[\d,]+(?:\.\d{1,2})?|[\d,]+(?:\.\d{1,2})?\s?(?:USD|INR|EUR|GBP))", text, re.I)
    if match:
        return clean_whitespace(match.group(1))
    return text[:32]


def normalize_review_dict(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Standardize a raw extracted review dictionary to the common schema."""
    text = clean_whitespace(raw.get("text") or raw.get("review_text") or "")
    if len(text) < 3:
        return None

    rating = parse_rating(raw.get("rating"), default=5.0)
    date = parse_date(raw.get("date"))
    author = clean_whitespace(raw.get("author")) or "Anonymous"
    verified = bool(raw.get("verified", False))
    helpful_votes = parse_helpful_votes(raw.get("helpful_votes"))

    return {
        "text": text,
        "rating": rating if rating is not None else 5.0,
        "date": date,
        "author": author,
        "verified": verified,
        "helpful_votes": helpful_votes,
    }


def deduplicate_reviews(reviews: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove exact duplicate review entries (same normalized text + author + date) while preserving order."""
    seen = set()
    unique: List[Dict[str, Any]] = []
    for r in reviews:
        key = (
            clean_whitespace(r.get("text", "")).lower(),
            clean_whitespace(r.get("author", "")).lower(),
            r.get("date") or "",
        )
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique
