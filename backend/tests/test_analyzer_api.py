"""Unit and API tests for product-level trust scoring, adjusted rating, and /api/analyze endpoints."""

import io
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import TRUST_SCORE_MODEL_WEIGHT, TRUST_SCORE_SIGNALS_WEIGHT
from app.main import app
from app.services.artifacts import artifact_manager
from app.services.product_analyzer import analyze_product_reviews
from extractors import FALLBACK_USER_MESSAGE, ExtractionBlockedError

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def client():
    artifact_manager.load_all()
    with TestClient(app) as c:
        yield c


# ----------------------------------------------------------------------------
# 1. Scoring Function & Product Signals Tests
# ----------------------------------------------------------------------------
def test_trust_score_trustworthy_product(client):
    product = {
        "title": "Sony WH-1000XM5 Headphones",
        "brand": "Sony",
        "price": "$348.00",
        "platform": "Amazon",
        "platform_id": "amazon",
        "platform_rating": 4.4,
        "url": "https://www.amazon.com/dp/B09XS7JWHH",
    }
    reviews = [
        {
            "text": "Used on three transatlantic flights. Active noise cancellation blocks cabin hum well, though the headband feels snug after four hours.",
            "rating": 4.0,
            "date": "2026-06-05",
            "author": "Elena P.",
            "verified": True,
            "helpful_votes": 14,
        },
        {
            "text": "Battery easily exceeds 25 hours with LDAC off. Call quality indoors is crisp, but microphone struggles in heavy wind.",
            "rating": 4.0,
            "date": "2026-07-12",
            "author": "Marcus T.",
            "verified": True,
            "helpful_votes": 7,
        },
        {
            "text": "Multipoint switching between my laptop and phone works reliably every morning. Ear pads stay comfortable during long coding sessions.",
            "rating": 5.0,
            "date": "2026-08-21",
            "author": "Sana K.",
            "verified": True,
            "helpful_votes": 5,
        },
        {
            "text": "Case is slightly bulkier than the XM4 because cups do not fold inward, but sound clarity and transparency mode are noticeably cleaner.",
            "rating": 4.0,
            "date": "2026-09-18",
            "author": "David W.",
            "verified": True,
            "helpful_votes": 9,
        },
    ]

    report = analyze_product_reviews(product, reviews, extraction_method="adapter:amazon")

    assert 1.0 <= report["trust_score"] <= 10.0
    assert report["trust_score"] >= 7.0
    assert report["trust_label"] in {"Trustworthy", "Mixed"}
    assert abs(
        (report["score_breakdown"]["model_weight"] + report["score_breakdown"]["signals_weight"]) - 1.0
    ) < 0.01
    assert report["score_breakdown"]["model_weight"] == TRUST_SCORE_MODEL_WEIGHT
    assert report["score_breakdown"]["signals_weight"] == TRUST_SCORE_SIGNALS_WEIGHT
    assert len(report["score_breakdown"]["signal_details"]) == 7
    assert report["summary"]["total_reviews"] == 4
    assert len(report["pros"]) >= 1
    assert len(report["cons"]) >= 1


def test_trust_score_manipulated_product_discounts_adjusted_rating(client):
    product = {
        "title": "Suspicious Generic Earbuds",
        "platform": "Flipkart",
        "platform_id": "flipkart",
        "platform_rating": 4.7,
        "url": "https://www.flipkart.com/earbuds/p/itm999",
    }
    reviews = [
        # Burst of duplicate/short/unverified 5-star spam on 2026-10-01
        {"text": "BEST PRODUCT EVER!! MUST BUY NOW!! 10/10 AWESOME!!", "rating": 5.0, "date": "2026-10-01", "author": "BotA", "verified": False, "helpful_votes": 0},
        {"text": "BEST PRODUCT EVER!! MUST BUY NOW!! 10/10 AWESOME!!", "rating": 5.0, "date": "2026-10-01", "author": "BotA", "verified": False, "helpful_votes": 0},
        {"text": "Good product must buy!!!", "rating": 5.0, "date": "2026-10-01", "author": "BotB", "verified": False, "helpful_votes": 0},
        {"text": "Awesome super nice product!!", "rating": 5.0, "date": "2026-10-01", "author": "BotC", "verified": False, "helpful_votes": 0},
        {"text": "Amazing product buy now!!", "rating": 5.0, "date": "2026-10-01", "author": "BotD", "verified": False, "helpful_votes": 0},
        # Detailed genuine critical reviews
        {"text": "Left earbud stopped charging within ten days and plastic hinge feels flimsy.", "rating": 1.0, "date": "2026-08-14", "author": "Rakesh M.", "verified": True, "helpful_votes": 18},
        {"text": "Audio constantly drops whenever I put my phone in my pocket; microphone is muffled.", "rating": 2.0, "date": "2026-09-03", "author": "Nisha R.", "verified": True, "helpful_votes": 11},
    ]

    report = analyze_product_reviews(product, reviews, extraction_method="adapter:flipkart")

    assert report["trust_score"] < 6.0
    assert report["trust_label"] in {"Likely manipulated", "Mixed"}
    assert report["summary"]["suspicious_count"] >= 4
    # Adjusted rating must be noticeably lower than the 4.7 platform rating once 5-star spam is discounted
    assert report["adjusted_rating"] < report["original_rating"]
    assert any(p["is_spike"] for p in report["reviews_over_time"])
    flagged_reasons = " ".join(" ".join(r["reasons"]) for r in report["reviews"] if r["flagged"])
    assert "Duplicate" in flagged_reasons


# ----------------------------------------------------------------------------
# 2. /api/analyze Endpoints Tests (Multi-platform + Fallback)
# ----------------------------------------------------------------------------
def test_supported_platforms_endpoint(client):
    res = client.get("/api/analyze/platforms")
    assert res.status_code == 200
    ids = {p["id"] for p in res.json()["platforms"]}
    assert {"amazon", "flipkart", "ebay", "walmart", "target"}.issubset(ids)


def test_analyze_invalid_url_returns_400(client):
    res = client.post("/api/analyze", json={"url": "ftp://invalid-scheme.com/item"})
    assert res.status_code == 400


def test_analyze_url_job_lifecycle_success(client):
    mocked_extraction = {
        "product": {
            "title": "Artisan Ceramic Pour-Over Dripper",
            "brand": "BrewCraft",
            "image": "https://shop.example.org/dripper.jpg",
            "price": "$34.50",
            "platform": "boutique.example.org",
            "platform_id": "generic",
            "platform_rating": 4.5,
            "url": "https://boutique.example.org/products/dripper",
        },
        "reviews": [
            {
                "text": "Retains heat remarkably well during morning pour-overs and cleans easily.",
                "rating": 5.0,
                "date": "2026-08-14",
                "author": "Maya Lin",
                "verified": True,
                "helpful_votes": 6,
            },
            {
                "text": "Sturdy glaze finish, fits standard V60 paper filters neatly without wobbling.",
                "rating": 4.0,
                "date": "2026-09-20",
                "author": "Alex G.",
                "verified": True,
                "helpful_votes": 2,
            },
        ],
        "extraction_method": "structured_data",
        "cached": False,
    }

    with patch("app.services.analysis_jobs.fetch_reviews", return_value=mocked_extraction):
        post_res = client.post(
            "/api/analyze",
            json={"url": "https://boutique.example.org/products/dripper"},
        )
        assert post_res.status_code == 200
        job_id = post_res.json()["job_id"]

        # Poll job status
        final_job = None
        for _ in range(20):
            get_res = client.get(f"/api/analyze/{job_id}")
            assert get_res.status_code == 200
            final_job = get_res.json()
            if final_job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)

        assert final_job is not None
        assert final_job["status"] == "completed"
        assert final_job["report"]["report_id"] == job_id
        assert final_job["report"]["product"]["title"] == "Artisan Ceramic Pour-Over Dripper"
        assert len(final_job["report"]["reviews"]) == 2


def test_analyze_url_blocked_sets_fallback_required(client):
    with patch("app.services.analysis_jobs.fetch_reviews", side_effect=ExtractionBlockedError()):
        post_res = client.post("/api/analyze", json={"url": "https://www.amazon.com/dp/B09XS7JWHH"})
        assert post_res.status_code == 200
        job_id = post_res.json()["job_id"]

        final_job = None
        for _ in range(20):
            get_res = client.get(f"/api/analyze/{job_id}")
            final_job = get_res.json()
            if final_job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)

        assert final_job["status"] == "failed"
        assert final_job["fallback_required"] is True
        assert final_job["error"] == FALLBACK_USER_MESSAGE


def test_analyze_manual_paste_and_csv_upload(client):
    # Pasted text fallback
    paste_res = client.post(
        "/api/analyze/manual",
        json={
            "product_title": "Test Kettle",
            "pasted_text": (
                "Boils water quietly and auto shutoff works smoothly every morning.\n\n"
                "BEST KETTLE EVER!! MUST BUY NOW!! 10/10!!"
            ),
            "default_rating": 4.0,
        },
    )
    assert paste_res.status_code == 200
    data = paste_res.json()
    assert data["status"] == "completed"
    assert data["report"]["summary"]["total_reviews"] == 2
    # Shareable report endpoint works for manual jobs too
    share_res = client.get(f"/api/analyze/{data['job_id']}")
    assert share_res.status_code == 200
    assert share_res.json()["report"]["product"]["title"] == "Test Kettle"

    # CSV upload fallback
    csv_bytes = (
        "review_text,rating,author,date,verified\n"
        '"Great ceramic build, heats evenly without scorching.",5,Rita,2026-09-01,true\n'
        '"Awesome super good product!!",5,Guest1,2026-09-02,false\n'
    ).encode("utf-8")
    csv_res = client.post(
        "/api/analyze/upload",
        files={"file": ("reviews.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"product_title": "Ceramic Pan"},
    )
    assert csv_res.status_code == 200
    assert csv_res.json()["report"]["summary"]["total_reviews"] == 2
