"""Application, extraction, and Trust Score configuration."""

import os
from pathlib import Path
from typing import List, Dict

from dotenv import load_dotenv

# Load backend/.env if present (does not overwrite existing OS env vars)
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)


def _get_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


# Extraction settings
MAX_REVIEWS_DEFAULT: int = max(1, min(1000, _get_int("MAX_REVIEWS", 200)))
SCRAPE_TIMEOUT_SECONDS: float = max(2.0, _get_float("SCRAPE_TIMEOUT_SECONDS", 12.0))
SCRAPE_MAX_RETRIES: int = max(0, min(5, _get_int("SCRAPE_MAX_RETRIES", 2)))
SCRAPE_DELAY_SECONDS: float = max(0.0, _get_float("SCRAPE_DELAY_SECONDS", 0.5))
EXTRACTOR_CACHE_TTL_SECONDS: int = max(0, _get_int("EXTRACTOR_CACHE_TTL_SECONDS", 1800))

# Optional Playwright & third-party API settings (disabled by default)
ENABLE_PLAYWRIGHT: bool = _get_bool("ENABLE_PLAYWRIGHT", False)
PLAYWRIGHT_TIMEOUT_MS: int = _get_int("PLAYWRIGHT_TIMEOUT_MS", 20000)

REVIEW_API_ENABLED: bool = _get_bool("REVIEW_API_ENABLED", False)
REVIEW_API_URL: str = os.getenv("REVIEW_API_URL", "").strip()
REVIEW_API_KEY: str = os.getenv("REVIEW_API_KEY", "").strip()

# Optional LLM summarization (falls back to local topic/keyword extraction if unset)
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

# Trust Score Blend Configuration (explainable weighted combination)
# Normalized so model_weight + signals_weight == 1.0
_raw_model_w = max(0.0, _get_float("TRUST_SCORE_MODEL_WEIGHT", 0.55))
_raw_signals_w = max(0.0, _get_float("TRUST_SCORE_SIGNALS_WEIGHT", 0.45))
_total_w = _raw_model_w + _raw_signals_w
if _total_w <= 0:
    TRUST_SCORE_MODEL_WEIGHT: float = 0.55
    TRUST_SCORE_SIGNALS_WEIGHT: float = 0.45
else:
    TRUST_SCORE_MODEL_WEIGHT = round(_raw_model_w / _total_w, 4)
    TRUST_SCORE_SIGNALS_WEIGHT = round(_raw_signals_w / _total_w, 4)

# Individual product-level signal weights (sum to 1.0 within the signals component)
PRODUCT_SIGNAL_WEIGHTS: Dict[str, float] = {
    "rating_distribution_skew": 0.14,
    "review_burst": 0.18,
    "duplicate_text_ratio": 0.18,
    "short_generic_ratio": 0.14,
    "unverified_ratio": 0.12,
    "reviewer_repetition": 0.12,
    "sentiment_rating_mismatch": 0.12,
}

# CORS origins
_DEFAULT_CORS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
_env_cors = os.getenv("CORS_ORIGINS", "")
CORS_ORIGINS: List[str] = (
    [o.strip() for o in _env_cors.split(",") if o.strip()]
    if _env_cors.strip()
    else _DEFAULT_CORS
)
