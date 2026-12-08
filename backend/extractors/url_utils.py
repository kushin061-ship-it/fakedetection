"""URL validation, tracking-parameter stripping, redirect resolution, and platform detection."""

import re
from typing import Dict, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from extractors.exceptions import InvalidURLError

# Short-link hostnames that should be expanded before normalizing / platform matching
SHORT_LINK_DOMAINS = {
    "amzn.to",
    "amzn.eu",
    "amzn.in",
    "a.co",
    "fkrt.it",
    "fkrt.cc",
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "ebay.us",
    "etsy.me",
    "wmt.co",
    "goto.walmart.com",
    "goto.target.com",
    "s.click.aliexpress.com",
    "myntr.it",
    "msho.in",
    "nykaa.onelink.me",
}

# Tracking query params (exact names or prefixes) to strip during URL normalization
TRACKING_PARAM_EXACT = {
    "fbclid",
    "gclid",
    "gclsrc",
    "dclid",
    "msclkid",
    "yclid",
    "igshid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_",
    "tag",
    "linkcode",
    "linkid",
    "camp",
    "creative",
    "creativeasin",
    "qid",
    "sr",
    "keywords",
    "psc",
    "dib",
    "dib_tag",
    "sp_csd",
    "crid",
    "sprefix",
    "cv_ct_cx",
    "th",
    "affid",
    "affextparam1",
    "affextparam2",
    "cmpid",
    "otracker",
    "otracker1",
    "ssid",
    "fm",
    "ppt",
    "ppn",
    "marketplace",
    "s",
    "store_name",
    "spm",
    "algo_pvid",
    "algo_exp_id",
    "btsid",
    "ws_ab_test",
    "curpage",
    "click_key",
    "ref_src",
    "ref_url",
    "ga_order",
    "ga_search_type",
    "ga_search_query",
    "organic_search_click",
    "_ga",
    "_gl",
    "_hsenc",
    "_hsmi",
}

TRACKING_PARAM_PREFIXES = (
    "utm_",
    "pf_rd_",
    "pd_rd_",
    "hsa_",
    "oly_",
    "vero_",
    "icid",
)

# Platform matching rules (domain regex -> canonical platform_id)
PLATFORM_DOMAIN_PATTERNS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("amazon", re.compile(r"(^|\.)amazon\.(com|in|co\.uk|de|fr|es|it|ca|co\.jp|com\.au|com\.br|com\.mx|nl|sg|ae|sa|se|pl|eg|com\.tr|com\.be)$")),
    ("flipkart", re.compile(r"(^|\.)flipkart\.com$")),
    ("ebay", re.compile(r"(^|\.)ebay\.(com|co\.uk|in|de|fr|es|it|ca|com\.au|nl|pl|at|ch|ie)$")),
    ("walmart", re.compile(r"(^|\.)walmart\.(com|ca)$")),
    ("aliexpress", re.compile(r"(^|\.)aliexpress\.(com|us|ru)$")),
    ("myntra", re.compile(r"(^|\.)myntra\.com$")),
    ("meesho", re.compile(r"(^|\.)meesho\.com$")),
    ("nykaa", re.compile(r"(^|\.)(nykaa|nykaafashion|nykaaman)\.com$")),
    ("bestbuy", re.compile(r"(^|\.)bestbuy\.(com|ca)$")),
    ("etsy", re.compile(r"(^|\.)etsy\.com$")),
    ("target", re.compile(r"(^|\.)target\.com$")),
)

PLATFORM_DISPLAY_NAMES: Dict[str, str] = {
    "amazon": "Amazon",
    "flipkart": "Flipkart",
    "ebay": "eBay",
    "walmart": "Walmart",
    "aliexpress": "AliExpress",
    "myntra": "Myntra",
    "meesho": "Meesho",
    "nykaa": "Nykaa",
    "bestbuy": "Best Buy",
    "etsy": "Etsy",
    "target": "Target",
    "generic": "Online Store",
}


def validate_url(raw_url: str) -> str:
    """Validate and lightly sanitize a user-supplied URL."""
    if not raw_url or not isinstance(raw_url, str):
        raise InvalidURLError("Please enter a product URL.")

    candidate = raw_url.strip()
    if not candidate:
        raise InvalidURLError("Please enter a product URL.")

    # Prepend https:// if user omitted scheme (e.g. "www.amazon.in/dp/...")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", candidate):
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise InvalidURLError("Only http:// and https:// product URLs are supported.")

    host = (parsed.hostname or "").lower()
    if not host or ("." not in host and host != "localhost"):
        raise InvalidURLError("Please enter a valid domain name (e.g. https://www.amazon.com/...).")

    return candidate


def _clean_amazon_path(path: str) -> str:
    """Shorten verbose Amazon /ref=... path segments while keeping ASIN/product path."""
    if "/ref=" in path:
        path = path.split("/ref=", 1)[0]
    return path or "/"


def normalize_url(raw_url: str) -> str:
    """Normalize a product URL by lowercasing host, stripping tracking params, and sorting remaining params."""
    valid = validate_url(raw_url)
    parsed = urlparse(valid)

    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = f":{parsed.port}" if parsed.port and parsed.port not in (80, 443) else ""
    netloc = f"{host}{port}"

    path = parsed.path or "/"
    platform = detect_platform_from_host(host)
    if platform == "amazon":
        path = _clean_amazon_path(path)

    # Collapse trailing slash for non-root paths
    if len(path) > 1:
        path = path.rstrip("/")

    # Filter tracking query parameters
    kept_params = []
    for k, v in parse_qsl(parsed.query, keep_blank_values=False):
        kl = k.lower()
        if kl in TRACKING_PARAM_EXACT or any(kl.startswith(p) for p in TRACKING_PARAM_PREFIXES):
            continue
        kept_params.append((k, v))

    # Flipkart: only keep product identifier params when present so cache hits stay high
    if platform == "flipkart" and kept_params:
        essential = [(k, v) for k, v in kept_params if k.lower() in {"pid", "lid", "marketplace"}]
        if essential:
            kept_params = essential

    kept_params.sort(key=lambda item: (item[0], item[1]))
    query = urlencode(kept_params)

    return urlunparse((scheme, netloc, path, "", query, ""))


def detect_platform_from_host(hostname: str) -> str:
    """Detect canonical platform identifier from a hostname."""
    host = (hostname or "").lower().strip()
    if host.startswith("www."):
        host_no_www = host[4:]
    else:
        host_no_www = host

    for platform_id, pattern in PLATFORM_DOMAIN_PATTERNS:
        if pattern.search(host) or pattern.search(host_no_www):
            return platform_id
    return "generic"


def detect_platform(url: str) -> str:
    """Detect canonical platform identifier from a URL."""
    parsed = urlparse(validate_url(url))
    return detect_platform_from_host(parsed.hostname or "")


def get_platform_display_name(platform_id: str, url: Optional[str] = None) -> str:
    """Return human-readable platform name, falling back to cleaned domain for generic sites."""
    if platform_id in PLATFORM_DISPLAY_NAMES and platform_id != "generic":
        return PLATFORM_DISPLAY_NAMES[platform_id]
    if url:
        host = (urlparse(url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host:
            return host
    return PLATFORM_DISPLAY_NAMES["generic"]


def is_short_link(url: str) -> bool:
    """Return True if the URL host is a known short-link / redirect domain."""
    host = (urlparse(validate_url(url)).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host in SHORT_LINK_DOMAINS


def resolve_redirects(
    url: str,
    http_client: Optional[httpx.Client] = None,
    timeout: float = 8.0,
) -> str:
    """Follow redirects (especially for short links like amzn.to / fkrt.it) and return final URL."""
    validated = validate_url(url)
    if not is_short_link(validated):
        return validated

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    owns_client = http_client is None
    client = http_client or httpx.Client(follow_redirects=True, timeout=timeout, headers=headers)
    try:
        try:
            resp = client.head(validated)
            if resp.url and str(resp.url) != validated:
                return str(resp.url)
        except httpx.HTTPError:
            pass

        try:
            resp = client.get(validated)
            if resp.url:
                return str(resp.url)
        except httpx.HTTPError:
            pass
    finally:
        if owns_client:
            client.close()

    return validated
