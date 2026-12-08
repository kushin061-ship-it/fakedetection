"""Platform-agnostic product review extraction package."""

from extractors.adapters import ADAPTER_REGISTRY, get_adapter, list_supported_platforms, register_adapter
from extractors.cache import extraction_cache
from extractors.exceptions import (
    FALLBACK_USER_MESSAGE,
    ExtractionBlockedError,
    ExtractionError,
    InvalidURLError,
    NoReviewsFoundError,
)
from extractors.manager import fetch_reviews
from extractors.url_utils import (
    detect_platform,
    get_platform_display_name,
    is_short_link,
    normalize_url,
    resolve_redirects,
    validate_url,
)

__all__ = [
    "ADAPTER_REGISTRY",
    "ExtractionBlockedError",
    "ExtractionError",
    "FALLBACK_USER_MESSAGE",
    "InvalidURLError",
    "NoReviewsFoundError",
    "detect_platform",
    "extraction_cache",
    "fetch_reviews",
    "get_adapter",
    "get_platform_display_name",
    "is_short_link",
    "list_supported_platforms",
    "normalize_url",
    "register_adapter",
    "resolve_redirects",
    "validate_url",
]
