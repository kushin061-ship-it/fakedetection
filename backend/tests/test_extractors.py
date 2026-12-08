"""Unit tests for URL normalization, platform detection, adapters, fallbacks, pagination, caching, and block detection."""

from pathlib import Path

import httpx
import pytest

from extractors import (
    FALLBACK_USER_MESSAGE,
    ExtractionBlockedError,
    InvalidURLError,
    NoReviewsFoundError,
    detect_platform,
    extraction_cache,
    fetch_reviews,
    normalize_url,
    resolve_redirects,
    validate_url,
)
from extractors.adapters import get_adapter, list_supported_platforms
from extractors.heuristic import extract_heuristic_reviews
from extractors.parsing import make_soup
from extractors.structured import extract_structured_data

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


# ----------------------------------------------------------------------------
# 1. URL Validation, Normalization, Redirect Resolution & Platform Detection
# ----------------------------------------------------------------------------
def test_url_validation_and_normalization():
    with pytest.raises(InvalidURLError):
        validate_url("")
    with pytest.raises(InvalidURLError):
        validate_url("ftp://amazon.com/dp/B09XS7JWHH")
    with pytest.raises(InvalidURLError):
        validate_url("not a valid url")

    raw = "https://WWW.Amazon.in/Sony-Headphones/dp/B09XS7JWHH/ref=sr_1_1?utm_source=google&utm_medium=cpc&tag=demo-21&qid=12345&th=1"
    norm = normalize_url(raw)
    assert norm == "https://www.amazon.in/Sony-Headphones/dp/B09XS7JWHH"

    fk_raw = "www.flipkart.com/boat-rockerz/p/itm123?pid=ACC123&otracker=search&cmpid=cmp"
    assert normalize_url(fk_raw) == "https://www.flipkart.com/boat-rockerz/p/itm123?pid=ACC123"


def test_platform_detection_regional_and_generic():
    assert detect_platform("https://www.amazon.com/dp/B09XS7JWHH") == "amazon"
    assert detect_platform("https://www.amazon.in/dp/B09XS7JWHH") == "amazon"
    assert detect_platform("https://www.amazon.co.uk/dp/B09XS7JWHH") == "amazon"
    assert detect_platform("https://www.amazon.de/dp/B09XS7JWHH") == "amazon"
    assert detect_platform("https://www.flipkart.com/item/p/123") == "flipkart"
    assert detect_platform("https://www.ebay.co.uk/itm/12345") == "ebay"
    assert detect_platform("https://www.walmart.com/ip/12345") == "walmart"
    assert detect_platform("https://www.aliexpress.com/item/123.html") == "aliexpress"
    assert detect_platform("https://www.myntra.com/shirts/123/buy") == "myntra"
    assert detect_platform("https://www.meesho.com/bedsheet/p/abc") == "meesho"
    assert detect_platform("https://www.nykaa.com/lip-balm/p/456") == "nykaa"
    assert detect_platform("https://www.bestbuy.com/site/mouse/123.p") == "bestbuy"
    assert detect_platform("https://www.etsy.com/listing/999/walnut-tray") == "etsy"
    assert detect_platform("https://www.target.com/p/vase/-/A-123") == "target"
    assert detect_platform("https://myshop.example.org/products/dripper") == "generic"


def test_short_link_redirect_resolution():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "amzn.to":
            return httpx.Response(
                301,
                headers={"Location": "https://www.amazon.in/dp/B09XS7JWHH?utm_source=share"},
                request=request,
            )
        return httpx.Response(200, text="<html></html>", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
        resolved = resolve_redirects("https://amzn.to/3XYZ", http_client=client)
        assert "amazon.in/dp/B09XS7JWHH" in resolved
        assert normalize_url(resolved) == "https://www.amazon.in/dp/B09XS7JWHH"


# ----------------------------------------------------------------------------
# 2. All 11 Dedicated Platform Adapters (Saved HTML Fixtures)
# ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "platform_id,fixture_file,url,expected_title_sub,min_reviews",
    [
        ("amazon", "amazon_product.html", "https://www.amazon.in/dp/B09XS7JWHH", "Sony WH-1000XM5", 2),
        ("flipkart", "flipkart_product.html", "https://www.flipkart.com/boat-450/p/itm123?pid=ACC123", "boAt Rockerz 450", 2),
        ("ebay", "ebay_product.html", "https://www.ebay.com/itm/123456", "Vintage Film Camera", 1),
        ("walmart", "walmart_product.html", "https://www.walmart.com/ip/kettle/123", "Electric Kettle", 1),
        ("aliexpress", "aliexpress_product.html", "https://www.aliexpress.com/item/1005.html", "Charging Cable", 1),
        ("myntra", "myntra_product.html", "https://www.myntra.com/shirts/roadster/1/buy", "Slim Fit Casual Shirt", 1),
        ("meesho", "meesho_product.html", "https://www.meesho.com/bedsheet/p/abc", "Bedsheet Set", 1),
        ("nykaa", "nykaa_product.html", "https://www.nykaa.com/lip-balm/p/123", "Lip Balm", 1),
        ("bestbuy", "bestbuy_product.html", "https://www.bestbuy.com/site/mx-master/999.p", "Logitech MX Master", 1),
        ("etsy", "etsy_product.html", "https://www.etsy.com/listing/555/walnut-organizer", "Walnut Desk Organizer", 1),
        ("target", "target_product.html", "https://www.target.com/p/vase/-/A-777", "Ceramic Table Vase", 1),
    ],
)
def test_platform_adapter_fixtures(platform_id, fixture_file, url, expected_title_sub, min_reviews):
    adapter = get_adapter(platform_id)
    assert adapter is not None
    html = _load_fixture(fixture_file)
    soup = make_soup(html)

    product = adapter.parse_product(soup, url)
    reviews = adapter.parse_reviews(soup, url)

    assert expected_title_sub in (product.get("title") or "")
    assert len(reviews) >= min_reviews
    for rev in reviews:
        assert set(rev.keys()) == {"text", "rating", "date", "author", "verified", "helpful_votes"}
        assert 1.0 <= rev["rating"] <= 5.0
        assert len(rev["text"]) > 5


def test_supported_platforms_registry_complete():
    platforms = {p["id"] for p in list_supported_platforms()}
    assert {
        "amazon", "flipkart", "ebay", "walmart", "aliexpress",
        "myntra", "meesho", "nykaa", "bestbuy", "etsy", "target",
    }.issubset(platforms)


# ----------------------------------------------------------------------------
# 3. Generic Structured Data & Heuristic DOM Extractors
# ----------------------------------------------------------------------------
def test_generic_jsonld_structured_extractor():
    html = _load_fixture("shopify_jsonld.html")
    url = "https://boutique.example.org/products/dripper"
    product, reviews = extract_structured_data(make_soup(html), url)

    assert product["title"] == "Artisan Ceramic Pour-Over Dripper"
    assert product["brand"] == "BrewCraft"
    assert product["price"] == "$34.50"
    assert product["platform_rating"] == 4.6
    assert len(reviews) == 2
    assert reviews[0]["author"] == "Maya Lin"
    assert reviews[0]["date"] == "2026-08-14"


def test_generic_heuristic_dom_extractor():
    html = _load_fixture("generic_heuristic.html")
    reviews = extract_heuristic_reviews(make_soup(html))

    assert len(reviews) == 2
    assert reviews[0]["rating"] == 5.0
    assert reviews[0]["verified"] is True
    assert reviews[0]["date"] == "2026-07-02"
    assert reviews[1]["rating"] == 2.0


# ----------------------------------------------------------------------------
# 4. End-to-end Orchestrator: Pagination, Caching, Blocks & Fallback Error
# ----------------------------------------------------------------------------
def test_fetch_reviews_pagination_and_caching():
    extraction_cache.clear()
    page1_html = _load_fixture("amazon_product.html")
    page2_html = """
    <html><body>
      <div data-hook="review">
        <span class="a-profile-name">Priya N.</span>
        <i data-hook="review-star-rating"><span class="a-icon-alt">4.0 out of 5 stars</span></i>
        <span data-hook="review-date">Reviewed in India on 18 October 2026</span>
        <span data-hook="review-body"><span>Good soundstage after EQ tweak, slightly warm on ears in summer.</span></span>
      </div>
    </body></html>
    """
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if "pageNumber=2" in str(request.url):
            return httpx.Response(200, text=page2_html, request=request)
        if "pageNumber=" in str(request.url):
            return httpx.Response(200, text="<html><body></body></html>", request=request)
        return httpx.Response(200, text=page1_html, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
        res1 = fetch_reviews(
            "https://www.amazon.in/dp/B09XS7JWHH?utm_source=test",
            max_reviews=10,
            use_cache=True,
            http_client=client,
            delay_seconds=0.0,
        )
        assert res1["cached"] is False
        assert res1["extraction_method"] == "adapter:amazon"
        assert res1["product"]["platform"] == "Amazon"
        assert len(res1["reviews"]) == 3

        calls_after_first = calls["count"]
        res2 = fetch_reviews(
            "https://www.amazon.in/dp/B09XS7JWHH?tag=other",
            max_reviews=10,
            use_cache=True,
            http_client=client,
            delay_seconds=0.0,
        )
        assert res2["cached"] is True
        assert calls["count"] == calls_after_first  # Served from cache without extra HTTP calls


def test_fetch_reviews_blocked_captcha_returns_fallback_message():
    extraction_cache.clear()
    captcha_html = "<html><head><title>Robot Check</title></head><body>Sorry, we just need to make sure you're not a robot. Type the characters you see below.</body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=captcha_html, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
        with pytest.raises(ExtractionBlockedError) as exc_info:
            fetch_reviews(
                "https://www.amazon.com/dp/B09XS7JWHH",
                use_cache=False,
                http_client=client,
                delay_seconds=0.0,
            )
        assert exc_info.value.message == FALLBACK_USER_MESSAGE


def test_fetch_reviews_no_reviews_raises_friendly_error():
    extraction_cache.clear()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html><body><h1>Empty Store Page</h1></body></html>", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
        with pytest.raises(NoReviewsFoundError) as exc_info:
            fetch_reviews(
                "https://unsupported.example.org/item/1",
                use_cache=False,
                http_client=client,
                delay_seconds=0.0,
            )
        assert exc_info.value.message == FALLBACK_USER_MESSAGE
