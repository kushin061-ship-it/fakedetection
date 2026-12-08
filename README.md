# FakeReviewAI (TrustLens) — Fake Review Detection Using Machine Learning

An end-to-end platform-agnostic **Product Review Authenticity & Trust Analysis** system built with **React + Vite + Tailwind CSS + Recharts** and **FastAPI + scikit-learn + XGBoost + SHAP**.

Paste any online product URL on `/detect` to extract reviews, run per-review ML predictions, evaluate product-level manipulation signals, and inspect an explainable **Trust Report** (shareable at `/report/:id`). If a site blocks automated fetching, users can seamlessly fall back to pasting reviews or uploading a CSV/JSON file.

---

## 1. Setup & Running Locally

### Backend (FastAPI + ML Pipeline)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Optional: copy .env.example to .env to customize weights, Playwright, or OpenAI key
copy .env.example .env

# Run the API server on port 8000
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Trained model & pipeline artifacts live in `backend/models/` (`best_model.joblib`, `feature_pipeline.joblib`, `results.json`).
- To retrain the ML pipeline from scratch:
  ```powershell
  python -m ml.run_pipeline
  ```

### Frontend (React + Vite)

```powershell
cd frontend
npm install

# Ensure frontend/.env has:
# VITE_API_URL=http://localhost:8000
# VITE_USE_MOCK=false

npm run dev
```

Open `http://localhost:5173/detect` in your browser.

---

## 2. Supported Platforms & Extraction Architecture

`backend/extractors/` implements a pluggable priority chain via `fetch_reviews(url)`:

1. **URL Normalization & Redirect Resolution:** Strips tracking parameters (`utm_*`, `ref`, `tag`, `fbclid`, `otracker`, etc.) and expands short links (`amzn.to`, `fkrt.it`, `bit.ly`, etc.).
2. **Dedicated Platform Adapters (`backend/extractors/adapters/`):**
   - **Amazon** (all regional domains: `.com`, `.in`, `.co.uk`, `.de`, `.fr`, `.ca`, `.co.jp`, etc.)
   - **Flipkart** (`flipkart.com`)
   - **eBay** (`ebay.*`)
   - **Walmart** (`walmart.com`, `.ca`)
   - **AliExpress** (`aliexpress.*`)
   - **Myntra** (`myntra.com`)
   - **Meesho** (`meesho.com`)
   - **Nykaa** (`nykaa.com`, `nykaafashion.com`, `nykaaman.com`)
   - **Best Buy** (`bestbuy.com`, `.ca`)
   - **Etsy** (`etsy.com`)
   - **Target** (`target.com`)
3. **Generic Structured-Data Extractor (`structured.py`):** Parses `application/ld+json` (`schema.org` `Product`, `Review`, `AggregateRating`), HTML microdata, and OpenGraph tags (works out-of-the-box on most Shopify, WooCommerce, and independent stores).
4. **Generic Heuristic DOM Extractor (`heuristic.py`):** Detects repeated review blocks containing star ratings, dates, and review text with BeautifulSoup.
5. **Optional Providers (`optional_providers.py`):** Disabled by default behind `ENABLE_PLAYWRIGHT=false` and `REVIEW_API_ENABLED=false` in `.env`.

### Adding a New Platform Adapter

1. Create `backend/extractors/adapters/<platform>.py` subclassing `BaseAdapter` (`platform_id`, `platform_name`, `parse_reviews`, optional `_parse_custom_product` and `build_review_page_url`).
2. Add the domain regex and display name in `backend/extractors/url_utils.py`.
3. Import and register the adapter instance in `backend/extractors/adapters/__init__.py`.
4. Add an HTML fixture and test case in `backend/tests/test_extractors.py`.

---

## 3. Explainable Trust Score & Product Signals

The 1–10 Trust Score blends:
- **(a) Per-Review ML Probability** (`TRUST_SCORE_MODEL_WEIGHT`, default `0.55`) from `best_model.joblib` (XGBoost).
- **(b) Product-Level Anomaly Signals** (`TRUST_SCORE_SIGNALS_WEIGHT`, default `0.45`):
  - Rating distribution skew
  - Time-window review bursts
  - Duplicate / near-duplicate text
  - Short generic phrasing
  - Unverified-purchase ratio
  - Reviewer repetition
  - Sentiment vs. star-rating mismatch

Thresholds: **Trustworthy** (`8.0–10.0`), **Mixed** (`5.0–7.9`), **Likely manipulated** (`1.0–4.9`).

---

## 4. Deployment (Hosting FastAPI Separately + `VITE_API_URL`)

The static frontend (`fakereviewai.embarko.app`) uses `VITE_USE_MOCK=true` in `frontend/.env.production` when no backend URL is configured, displaying a **"Demo data"** banner.

To connect the hosted frontend to a live FastAPI backend:
1. Deploy `backend/` as a separate server app (for example, `fakereviewai-api.embarko.app`) running:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```
   Set `CORS_ORIGINS=https://fakereviewai.embarko.app` in the backend environment variables.
2. Update `frontend/.env.production`:
   ```env
   VITE_API_URL=https://fakereviewai-api.embarko.app
   VITE_USE_MOCK=false
   ```
3. Rebuild and redeploy `frontend/`.

---

## 5. Running Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

---

## 6. Responsible Use & Limitations

- **Respect Terms of Service & Bot Protection:** This tool uses polite rate limits and retries, and **never bypasses CAPTCHAs or anti-bot walls**. When a platform blocks automated fetching, the UI prompts you to paste reviews or upload a CSV instead.
- **Model Limitations:** `best_model.joblib` was trained on synthetic review data; trust scores, adjusted ratings, and review flags are statistical estimates, not definitive proof.
