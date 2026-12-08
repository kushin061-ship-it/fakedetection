"""Product-level review analysis combining existing ML model predictions with aggregate trust signals."""

import logging
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np
import pandas as pd

from app.config import (
    OPENAI_API_KEY,
    OPENAI_MODEL,
    PRODUCT_SIGNAL_WEIGHTS,
    TRUST_SCORE_MODEL_WEIGHT,
    TRUST_SCORE_SIGNALS_WEIGHT,
)
from app.services.artifacts import artifact_manager
from ml.features import LeakageFreeTabularTransformer, _compute_sentiment_safe

logger = logging.getLogger("app.services.product_analyzer")

_GENERIC_PHRASES = (
    "good product",
    "nice product",
    "best product",
    "must buy",
    "value for money",
    "awesome",
    "superb",
    "ok product",
    "very good",
    "worth buying",
    "five stars",
    "highly recommended",
    "waste of money",
    "worst product",
)

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "have", "from", "they", "been",
    "were", "very", "just", "more", "about", "when", "what", "will", "your",
    "there", "their", "which", "would", "could", "really", "also", "some", "only",
    "into", "than", "then", "them", "good", "great", "nice", "product", "item",
    "bought", "buy", "using", "used", "after", "month", "months", "week", "weeks",
    "days", "time", "price", "quality", "works", "work", "still", "much", "even",
}


def _tokenize_simple(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]{2,}", (text or "").lower())


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _compute_near_duplicates(texts: List[str]) -> Tuple[List[bool], float]:
    """Identify reviews that are exact or near-duplicate (>=0.78 Jaccard) to another review."""
    n = len(texts)
    if n <= 1:
        return [False] * n, 0.0

    token_sets = [set(_tokenize_simple(t)) for t in texts]
    cleaned = [re.sub(r"\W+", " ", t.lower()).strip() for t in texts]
    is_dup = [False] * n

    counts = Counter(cleaned)
    for idx, c in enumerate(cleaned):
        if c and counts[c] > 1:
            is_dup[idx] = True

    # Pairwise check capped for performance on large batches
    cap = min(n, 250)
    for i in range(cap):
        if len(token_sets[i]) < 3:
            continue
        for j in range(i + 1, cap):
            if is_dup[i] and is_dup[j]:
                continue
            if len(token_sets[j]) < 3:
                continue
            if _jaccard(token_sets[i], token_sets[j]) >= 0.78:
                is_dup[i] = True
                is_dup[j] = True

    ratio = sum(is_dup) / n
    return is_dup, round(min(1.0, ratio * 2.5), 3)


def _detect_burst_periods(dates: List[Optional[str]]) -> Tuple[set, set, float]:
    """Detect suspicious date/month bursts where volume far exceeds baseline."""
    valid_dates = [d for d in dates if d]
    if len(valid_dates) < 4:
        return set(), set(), 0.0

    day_counts = Counter(valid_dates)
    spike_days = set()
    if len(day_counts) >= 2:
        vals = list(day_counts.values())
        median_day = float(np.median(vals))
        threshold_day = max(3.0, median_day * 2.5)
        for day, cnt in day_counts.items():
            if cnt >= threshold_day and (cnt / len(valid_dates)) >= 0.25:
                spike_days.add(day)

    month_counts = Counter(d[:7] for d in valid_dates)
    spike_months = set()
    if len(month_counts) >= 2:
        m_vals = list(month_counts.values())
        median_m = float(np.median(m_vals))
        threshold_m = max(4.0, median_m * 2.2)
        for m, cnt in month_counts.items():
            if cnt >= threshold_m:
                spike_months.add(m)

    burst_hits = sum(1 for d in valid_dates if d in spike_days or d[:7] in spike_months)
    burst_score = round(min(1.0, (burst_hits / len(valid_dates)) * 1.8), 3)
    return spike_days, spike_months, burst_score


def _extract_pros_cons_local(genuine_reviews: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    """Extract readable Pros and Cons summaries from genuine reviews using keyword/sentiment clauses."""
    pro_clauses: List[str] = []
    con_clauses: List[str] = []
    pos_keywords: Counter = Counter()
    neg_keywords: Counter = Counter()

    for rev in genuine_reviews:
        text = rev["text"]
        rating = float(rev["rating"])
        polarity, _ = _compute_sentiment_safe(text)

        # Split into clauses for contrastive sentences ("Battery is great but charger is slow")
        sentences = re.split(r"[.!;]+", text)
        for sent in sentences:
            s = sent.strip()
            if len(s) < 12:
                continue
            # Split on "but" / "though" / "however"
            parts = re.split(r"\b(?:but|though|however)\b", s, flags=re.IGNORECASE)
            if len(parts) > 1:
                if len(parts[0].strip()) >= 10:
                    pro_clauses.append(parts[0].strip())
                if len(parts[1].strip()) >= 10:
                    con_clauses.append(parts[1].strip())
            else:
                if rating >= 4.0 and polarity >= 0.0:
                    pro_clauses.append(s)
                elif rating <= 3.0 or polarity < -0.05:
                    con_clauses.append(s)

        tokens = [t for t in _tokenize_simple(text) if t not in _STOPWORDS and len(t) >= 4]
        if rating >= 4.0:
            pos_keywords.update(tokens)
        if rating <= 3.0 or polarity < 0:
            neg_keywords.update(tokens)

    def _dedup_short(items: List[str], limit: int = 5) -> List[str]:
        out: List[str] = []
        seen = set()
        for item in items:
            clean = item[0].upper() + item[1:] if len(item) > 1 else item
            if len(clean) > 120:
                clean = clean[:117].rsplit(" ", 1)[0] + "..."
            key = clean.lower()[:40]
            if key not in seen:
                seen.add(key)
                out.append(clean)
            if len(out) >= limit:
                break
        return out

    pros = _dedup_short(pro_clauses, limit=5)
    cons = _dedup_short(con_clauses, limit=5)

    if not pros and pos_keywords:
        top_pos = ", ".join(w for w, _ in pos_keywords.most_common(4))
        pros = [f"Frequently praised aspects in genuine reviews: {top_pos}."]
    if not cons and neg_keywords:
        top_neg = ", ".join(w for w, _ in neg_keywords.most_common(4))
        cons = [f"Common concerns noted by buyers: {top_neg}."]
    if not pros:
        pros = ["Not enough detailed genuine positive feedback was available to summarize."]
    if not cons:
        cons = ["No major recurring drawbacks surfaced among the analyzed genuine reviews."]

    return pros, cons


def _extract_pros_cons_with_optional_llm(
    genuine_reviews: List[Dict[str, Any]],
    product_title: str,
) -> Tuple[List[str], List[str]]:
    """Use OpenAI if OPENAI_API_KEY is configured; otherwise fall back to local extraction."""
    if not OPENAI_API_KEY or not genuine_reviews:
        return _extract_pros_cons_local(genuine_reviews)

    sample_texts = "\n".join(
        f"- ({r['rating']}★) {r['text'][:240]}" for r in genuine_reviews[:25]
    )
    prompt = (
        f"Summarize concise Pros and Cons for '{product_title}' strictly from these genuine buyer reviews. "
        'Return JSON only: {"pros": ["..."], "cons": ["..."]} with max 4 bullet points each.\n'
        f"{sample_texts}"
    )
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={
                    "model": OPENAI_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                },
            )
            if resp.status_code == 200:
                import json
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                pros = [str(p) for p in parsed.get("pros", [])[:5] if p]
                cons = [str(c) for c in parsed.get("cons", [])[:5] if c]
                if pros or cons:
                    return pros or ["No specific pros extracted."], cons or ["No major cons reported."]
    except Exception as exc:
        logger.warning(f"Optional LLM pros/cons failed, falling back to local extractor: {exc}")

    return _extract_pros_cons_local(genuine_reviews)


def _score_label(trust_score: float) -> str:
    if trust_score >= 8.0:
        return "Trustworthy"
    if trust_score >= 5.0:
        return "Mixed"
    return "Likely manipulated"


def analyze_product_reviews(
    product: Dict[str, Any],
    reviews: List[Dict[str, Any]],
    extraction_method: str = "unknown",
    cached: bool = False,
) -> Dict[str, Any]:
    """Run existing ML model + product-level trust signals on fetched/pasted reviews."""
    artifact_manager.ensure_loaded()

    if not reviews:
        raise ValueError("At least one review is required for analysis.")

    pipeline = artifact_manager.feature_pipeline
    model = artifact_manager.best_model

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    product_id = product.get("platform_id") or "PRD-URL"

    # Build batch dataframe for the trained feature pipeline
    rows = []
    author_counts = Counter((r.get("author") or "Anonymous").strip().lower() for r in reviews)

    for r in reviews:
        author = (r.get("author") or "Anonymous").strip() or "Anonymous"
        date_val = r.get("date") or today_str
        text = str(r.get("text") or "").strip()
        rating_val = int(round(min(5.0, max(1.0, float(r.get("rating") or 5.0)))))
        rows.append(
            {
                "review_text": text,
                "rating": rating_val,
                "reviewer_id": author if author.lower() != "anonymous" else "ANON_USER",
                "date": date_val,
                "product_id": product_id,
                "clean_text": LeakageFreeTabularTransformer.clean_text(text),
                "same_day_review_count": float(max(1, author_counts[author.lower()])),
            }
        )

    batch_df = pd.DataFrame(rows)
    X_mat = pipeline.transform(batch_df)
    if hasattr(model, "predict_proba"):
        ml_probs = model.predict_proba(X_mat)[:, 1]
    else:
        ml_probs = model.predict(X_mat).astype(float)

    texts = [r["text"] for r in reviews]
    dates = [r.get("date") for r in reviews]
    ratings = [float(r.get("rating") or 5.0) for r in reviews]

    # Product-level signals
    dup_flags, dup_score = _compute_near_duplicates(texts)
    spike_days, spike_months, burst_score = _detect_burst_periods(dates)

    n = len(reviews)
    extreme_count = sum(1 for rt in ratings if rt >= 4.5 or rt <= 1.5)
    five_star_count = sum(1 for rt in ratings if rt >= 4.5)
    extreme_ratio = extreme_count / n
    # Polarization or suspicious 5-star flood (>82% 5-star with short reviews or unverified)
    skew_score = round(min(1.0, max(0.0, (extreme_ratio - 0.55) / 0.45)), 3) if n >= 3 else round(extreme_ratio * 0.4, 3)

    short_generic_flags: List[bool] = []
    mismatch_flags: List[bool] = []
    for text, rt in zip(texts, ratings):
        words = _tokenize_simple(text)
        lower_t = text.lower()
        is_short_gen = (len(words) <= 10 and (len(words) <= 5 or any(p in lower_t for p in _GENERIC_PHRASES)))
        short_generic_flags.append(is_short_gen)

        polarity, _ = _compute_sentiment_safe(text)
        mismatch = (rt >= 4.5 and polarity < -0.15) or (rt <= 1.5 and polarity > 0.15)
        mismatch_flags.append(mismatch)

    short_generic_score = round(min(1.0, (sum(short_generic_flags) / n) * 1.6), 3)
    mismatch_score = round(min(1.0, (sum(mismatch_flags) / n) * 2.5), 3)

    unverified_count = sum(1 for r in reviews if not bool(r.get("verified", False)))
    unverified_score = round(unverified_count / n, 3)

    repeat_authors = {
        a for a, cnt in author_counts.items()
        if cnt > 1 and a not in {"anonymous", "amazon customer", "flipkart customer", "guest"}
    }
    repeat_flags = [(r.get("author") or "Anonymous").strip().lower() in repeat_authors for r in reviews]
    repetition_score = round(min(1.0, (sum(repeat_flags) / n) * 2.5), 3)

    signal_scores: Dict[str, float] = {
        "rating_distribution_skew": skew_score,
        "review_burst": burst_score,
        "duplicate_text_ratio": dup_score,
        "short_generic_ratio": short_generic_score,
        "unverified_ratio": unverified_score,
        "reviewer_repetition": repetition_score,
        "sentiment_rating_mismatch": mismatch_score,
    }

    # Evaluate each review and construct reasons
    analyzed_reviews: List[Dict[str, Any]] = []
    genuine_subset: List[Dict[str, Any]] = []

    for idx, r in enumerate(reviews):
        p = round(float(ml_probs[idx]), 3)
        reasons: List[str] = []

        if p >= 0.50:
            reasons.append(f"ML model flagged deceptive language patterns ({round(p * 100)}% probability)")
        if dup_flags[idx]:
            reasons.append("Duplicate or near-duplicate review text")
        d = r.get("date")
        if d and (d in spike_days or d[:7] in spike_months):
            reasons.append("Posted during suspicious review burst")
        if short_generic_flags[idx]:
            reasons.append("Very short generic phrasing")
        if repeat_flags[idx]:
            reasons.append("Repeat reviewer on same product")
        if mismatch_flags[idx]:
            reasons.append("Text sentiment mismatches star rating")
        if not bool(r.get("verified", False)):
            reasons.append("Unverified purchase")

        # Count strong non-ML signals (excluding unverified alone)
        strong_signals = sum([
            dup_flags[idx],
            bool(d and (d in spike_days or d[:7] in spike_months)),
            short_generic_flags[idx],
            repeat_flags[idx],
            mismatch_flags[idx],
        ])
        is_suspicious = (p >= 0.50) or dup_flags[idx] or (p >= 0.35 and strong_signals >= 2)
        label = "fake" if is_suspicious else "genuine"

        if not reasons and not is_suspicious:
            reasons.append("Natural phrasing and balanced review profile")

        item = {
            "id": f"REV-{idx + 1:03d}",
            "text": r["text"],
            "rating": float(r["rating"]),
            "date": r.get("date"),
            "author": r.get("author") or "Anonymous",
            "verified": bool(r.get("verified", False)),
            "helpful_votes": int(r.get("helpful_votes") or 0),
            "fake_probability": p,
            "confidence": round(abs(p - 0.50) * 2.0, 3),
            "label": label,
            "flagged": is_suspicious,
            "reasons": reasons,
        }
        analyzed_reviews.append(item)
        if not is_suspicious:
            genuine_subset.append(item)

    # Combine ML probability + Product signals into explainable Trust Score (1-10)
    avg_fake_prob = float(np.mean(ml_probs))
    model_trust_0_1 = max(0.0, min(1.0, 1.0 - avg_fake_prob))

    weighted_signal_risk = sum(
        signal_scores[k] * PRODUCT_SIGNAL_WEIGHTS[k] for k in PRODUCT_SIGNAL_WEIGHTS
    )
    signals_trust_0_1 = max(0.0, min(1.0, 1.0 - weighted_signal_risk))

    combined_trust_0_1 = (
        TRUST_SCORE_MODEL_WEIGHT * model_trust_0_1
        + TRUST_SCORE_SIGNALS_WEIGHT * signals_trust_0_1
    )
    trust_score = round(min(10.0, max(1.0, 1.0 + 9.0 * combined_trust_0_1)), 1)
    trust_label = _score_label(trust_score)

    # Original vs Adjusted Rating
    sample_avg_rating = round(float(np.mean(ratings)), 2)
    original_rating = float(product.get("platform_rating") or sample_avg_rating)

    weights = []
    for item in analyzed_reviews:
        if item["flagged"]:
            w = max(0.05, (1.0 - item["fake_probability"]) ** 2 * 0.25)
        else:
            w = max(0.4, 1.0 - item["fake_probability"] * 0.5)
        weights.append(w)

    if sum(weights) > 0:
        adjusted_rating = round(
            sum(r * w for r, w in zip(ratings, weights)) / sum(weights), 2
        )
    else:
        adjusted_rating = sample_avg_rating

    # Counts & distributions
    suspicious_count = sum(1 for r in analyzed_reviews if r["flagged"])
    genuine_count = n - suspicious_count

    rating_distribution = []
    for star in (5, 4, 3, 2, 1):
        matching = [r for r in analyzed_reviews if int(round(r["rating"])) == star]
        susp_s = sum(1 for r in matching if r["flagged"])
        rating_distribution.append(
            {
                "stars": f"{star}★",
                "star_value": star,
                "count": len(matching),
                "genuine": len(matching) - susp_s,
                "suspicious": susp_s,
            }
        )

    # Timeline grouped by month (YYYY-MM) or date if fewer than 2 distinct months
    distinct_months = {r["date"][:7] for r in analyzed_reviews if r.get("date")}
    use_day_granularity = len(distinct_months) <= 1

    timeline_buckets: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "genuine": 0, "suspicious": 0, "ratings": []}
    )
    for r in analyzed_reviews:
        d = r.get("date")
        if not d:
            continue
        period = d if use_day_granularity else d[:7]
        timeline_buckets[period]["total"] += 1
        timeline_buckets[period]["ratings"].append(r["rating"])
        if r["flagged"]:
            timeline_buckets[period]["suspicious"] += 1
        else:
            timeline_buckets[period]["genuine"] += 1

    reviews_over_time = []
    for period in sorted(timeline_buckets.keys()):
        b = timeline_buckets[period]
        is_spike = (period in spike_days) or (period in spike_months) or (
            b["total"] >= 3 and (b["suspicious"] / max(1, b["total"])) >= 0.5
        )
        reviews_over_time.append(
            {
                "period": period,
                "total": b["total"],
                "genuine": b["genuine"],
                "suspicious": b["suspicious"],
                "avg_rating": round(float(np.mean(b["ratings"])), 2),
                "is_spike": bool(is_spike),
            }
        )

    pros, cons = _extract_pros_cons_with_optional_llm(
        genuine_subset or analyzed_reviews,
        product.get("title") or "Product",
    )

    signal_labels = {
        "rating_distribution_skew": "Rating Distribution Skew",
        "review_burst": "Time-Window Review Bursts",
        "duplicate_text_ratio": "Duplicate / Near-Duplicate Text",
        "short_generic_ratio": "Short Generic Phrasing",
        "unverified_ratio": "Unverified Purchase Ratio",
        "reviewer_repetition": "Reviewer Repetition",
        "sentiment_rating_mismatch": "Sentiment vs. Rating Mismatch",
    }

    signal_details = [
        {
            "key": k,
            "label": signal_labels[k],
            "risk_score": signal_scores[k],
            "weight": PRODUCT_SIGNAL_WEIGHTS[k],
        }
        for k in PRODUCT_SIGNAL_WEIGHTS
    ]

    verdict = (
        f"Analyzed {n} reviews: {genuine_count} appear genuine and {suspicious_count} show "
        f"suspicious patterns ({round((suspicious_count / n) * 100)}% flagged). "
        f"Overall authenticity is rated {trust_label} ({trust_score}/10)."
    )

    return {
        "product": {
            "title": product.get("title") or "Product Review Analysis",
            "brand": product.get("brand"),
            "image": product.get("image"),
            "price": product.get("price"),
            "platform": product.get("platform") or "Online Store",
            "platform_id": product.get("platform_id") or "generic",
            "url": product.get("url") or "",
        },
        "trust_score": trust_score,
        "trust_label": trust_label,
        "verdict": verdict,
        "original_rating": round(original_rating, 2),
        "sample_avg_rating": sample_avg_rating,
        "adjusted_rating": adjusted_rating,
        "summary": {
            "total_reviews": n,
            "genuine_count": genuine_count,
            "suspicious_count": suspicious_count,
            "suspicious_percentage": round((suspicious_count / n) * 100, 1),
            "genuine_percentage": round((genuine_count / n) * 100, 1),
            "verified_count": n - unverified_count,
            "unverified_count": unverified_count,
        },
        "score_breakdown": {
            "model_weight": TRUST_SCORE_MODEL_WEIGHT,
            "signals_weight": TRUST_SCORE_SIGNALS_WEIGHT,
            "model_score_10": round(1.0 + 9.0 * model_trust_0_1, 2),
            "signals_score_10": round(1.0 + 9.0 * signals_trust_0_1, 2),
            "avg_fake_probability": round(avg_fake_prob, 3),
            "model_name": artifact_manager.best_model_id,
            "signal_details": signal_details,
        },
        "rating_distribution": rating_distribution,
        "reviews_over_time": reviews_over_time,
        "pros": pros,
        "cons": cons,
        "reviews": analyzed_reviews,
        "extraction_method": extraction_method,
        "cached": cached,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "disclaimer": (
            "Preliminary analytical estimate. The underlying ML classifier was trained on synthetic "
            "review data, automated fetching may be blocked by some sites, and flagged results are "
            "statistical estimates rather than proof."
        ),
    }
