/**
 * Demo-mode analyzer for /api/analyze endpoints when VITE_USE_MOCK=true.
 * Clearly marks reports with `is_demo: true` so the UI displays a "Demo data" banner.
 */
import { mockPredictReview } from './predict.js';

const DEMO_STORE_KEY = 'tl_demo_analysis_jobs';

function _loadStore() {
  try {
    return JSON.parse(sessionStorage.getItem(DEMO_STORE_KEY) || '{}');
  } catch {
    return {};
  }
}

function _saveJob(job) {
  try {
    const store = _loadStore();
    store[job.job_id] = job;
    sessionStorage.setItem(DEMO_STORE_KEY, JSON.stringify(store));
  } catch {
    // Ignore storage quota issues
  }
}

function _detectDemoPlatform(url) {
  const lower = (url || '').toLowerCase();
  if (lower.includes('amazon.')) return { id: 'amazon', name: 'Amazon' };
  if (lower.includes('flipkart.')) return { id: 'flipkart', name: 'Flipkart' };
  if (lower.includes('ebay.')) return { id: 'ebay', name: 'eBay' };
  if (lower.includes('walmart.')) return { id: 'walmart', name: 'Walmart' };
  if (lower.includes('aliexpress.')) return { id: 'aliexpress', name: 'AliExpress' };
  if (lower.includes('myntra.')) return { id: 'myntra', name: 'Myntra' };
  if (lower.includes('meesho.')) return { id: 'meesho', name: 'Meesho' };
  if (lower.includes('nykaa.')) return { id: 'nykaa', name: 'Nykaa' };
  if (lower.includes('bestbuy.')) return { id: 'bestbuy', name: 'Best Buy' };
  if (lower.includes('etsy.')) return { id: 'etsy', name: 'Etsy' };
  if (lower.includes('target.')) return { id: 'target', name: 'Target' };
  try {
    const host = new URL(url.startsWith('http') ? url : `https://${url}`).hostname.replace(/^www\./, '');
    return { id: 'generic', name: host || 'Online Store' };
  } catch {
    return { id: 'generic', name: 'Online Store' };
  }
}

function _buildReportFromReviews(product, rawReviews, method, jobId) {
  const scored = rawReviews.map((r, idx) => {
    const pred = mockPredictReview({ review_text: r.text, rating: r.rating, is_verified: r.verified });
    const fakeProb = pred.fake_probability;
    const isSuspicious = fakeProb >= 0.5;
    const reasons = [];
    if (isSuspicious) reasons.push(`Demo heuristic flagged suspicious language (${Math.round(fakeProb * 100)}%)`);
    if (r._dup) reasons.push('Duplicate or near-duplicate review text');
    if (r._burst) reasons.push('Posted during suspicious review burst');
    if (r.text.split(/\s+/).length <= 8) reasons.push('Very short generic phrasing');
    if (!r.verified) reasons.push('Unverified purchase');
    if (!reasons.length) reasons.push('Natural phrasing and balanced review profile');
    return {
      id: `REV-${String(idx + 1).padStart(3, '0')}`,
      text: r.text,
      rating: r.rating,
      date: r.date || '2026-10-12',
      author: r.author || 'Anonymous',
      verified: Boolean(r.verified),
      helpful_votes: Number(r.helpful_votes || 0),
      fake_probability: fakeProb,
      confidence: parseFloat((Math.abs(fakeProb - 0.5) * 2).toFixed(3)),
      label: isSuspicious ? 'fake' : 'genuine',
      flagged: isSuspicious,
      reasons,
    };
  });

  const total = scored.length;
  const suspCount = scored.filter((r) => r.flagged).length;
  const genCount = total - suspCount;
  const avgFake = scored.reduce((s, r) => s + r.fake_probability, 0) / Math.max(1, total);

  const dupScore = parseFloat(Math.min(1, (scored.filter((r) => r.reasons.some((x) => x.includes('Duplicate'))).length / Math.max(1, total)) * 2.5).toFixed(3));
  const burstScore = parseFloat(Math.min(1, (scored.filter((r) => r.reasons.some((x) => x.includes('burst'))).length / Math.max(1, total)) * 1.8).toFixed(3));
  const shortScore = parseFloat(Math.min(1, (scored.filter((r) => r.reasons.some((x) => x.includes('short'))).length / Math.max(1, total)) * 1.6).toFixed(3));
  const unverifiedScore = parseFloat((scored.filter((r) => !r.verified).length / Math.max(1, total)).toFixed(3));

  const signalDetails = [
    { key: 'rating_distribution_skew', label: 'Rating Distribution Skew', risk_score: 0.25, weight: 0.14 },
    { key: 'review_burst', label: 'Time-Window Review Bursts', risk_score: burstScore, weight: 0.18 },
    { key: 'duplicate_text_ratio', label: 'Duplicate / Near-Duplicate Text', risk_score: dupScore, weight: 0.18 },
    { key: 'short_generic_ratio', label: 'Short Generic Phrasing', risk_score: shortScore, weight: 0.14 },
    { key: 'unverified_ratio', label: 'Unverified Purchase Ratio', risk_score: unverifiedScore, weight: 0.12 },
    { key: 'reviewer_repetition', label: 'Reviewer Repetition', risk_score: 0.1, weight: 0.12 },
    { key: 'sentiment_rating_mismatch', label: 'Sentiment vs. Rating Mismatch', risk_score: 0.08, weight: 0.12 },
  ];

  const signalsRisk = signalDetails.reduce((acc, s) => acc + s.risk_score * s.weight, 0);
  const modelScore10 = parseFloat((1 + 9 * (1 - avgFake)).toFixed(2));
  const signalsScore10 = parseFloat((1 + 9 * (1 - signalsRisk)).toFixed(2));
  const trustScore = parseFloat(Math.min(10, Math.max(1, 0.55 * modelScore10 + 0.45 * signalsScore10)).toFixed(1));
  const trustLabel = trustScore >= 8 ? 'Trustworthy' : trustScore >= 5 ? 'Mixed' : 'Likely manipulated';

  const origRating = product.platform_rating || parseFloat((scored.reduce((s, r) => s + r.rating, 0) / total).toFixed(2));
  let wSum = 0;
  let rWSum = 0;
  scored.forEach((r) => {
    const w = r.flagged ? 0.1 : 1.0;
    wSum += w;
    rWSum += r.rating * w;
  });
  const adjustedRating = parseFloat((rWSum / Math.max(0.01, wSum)).toFixed(2));

  const ratingDist = [5, 4, 3, 2, 1].map((star) => {
    const items = scored.filter((r) => Math.round(r.rating) === star);
    const sCount = items.filter((r) => r.flagged).length;
    return { stars: `${star}★`, star_value: star, count: items.length, genuine: items.length - sCount, suspicious: sCount };
  });

  const timelineMap = {};
  scored.forEach((r) => {
    const period = (r.date || '2026-10-01').slice(0, 7);
    if (!timelineMap[period]) timelineMap[period] = { period, total: 0, genuine: 0, suspicious: 0, ratings: [] };
    timelineMap[period].total += 1;
    timelineMap[period].ratings.push(r.rating);
    if (r.flagged) timelineMap[period].suspicious += 1;
    else timelineMap[period].genuine += 1;
  });
  const reviewsOverTime = Object.values(timelineMap)
    .sort((a, b) => a.period.localeCompare(b.period))
    .map((b) => ({
      period: b.period,
      total: b.total,
      genuine: b.genuine,
      suspicious: b.suspicious,
      avg_rating: parseFloat((b.ratings.reduce((x, y) => x + y, 0) / b.ratings.length).toFixed(2)),
      is_spike: b.suspicious / Math.max(1, b.total) >= 0.5,
    }));

  return {
    report_id: jobId,
    is_demo: true,
    product: {
      title: product.title,
      brand: product.brand || null,
      image: product.image || null,
      price: product.price || null,
      platform: product.platform,
      platform_id: product.platform_id,
      url: product.url || '',
    },
    trust_score: trustScore,
    trust_label: trustLabel,
    verdict: `Demo estimate over ${total} reviews: ${genCount} appear genuine and ${suspCount} show suspicious patterns (${trustLabel}, ${trustScore}/10).`,
    original_rating: origRating,
    sample_avg_rating: parseFloat((scored.reduce((s, r) => s + r.rating, 0) / total).toFixed(2)),
    adjusted_rating: adjustedRating,
    summary: {
      total_reviews: total,
      genuine_count: genCount,
      suspicious_count: suspCount,
      suspicious_percentage: parseFloat(((suspCount / total) * 100).toFixed(1)),
      genuine_percentage: parseFloat(((genCount / total) * 100).toFixed(1)),
      verified_count: scored.filter((r) => r.verified).length,
      unverified_count: scored.filter((r) => !r.verified).length,
    },
    score_breakdown: {
      model_weight: 0.55,
      signals_weight: 0.45,
      model_score_10: modelScore10,
      signals_score_10: signalsScore10,
      avg_fake_probability: parseFloat(avgFake.toFixed(3)),
      model_name: 'xgboost (demo mode)',
      signal_details: signalDetails,
    },
    rating_distribution: ratingDist,
    reviews_over_time: reviewsOverTime,
    pros: [
      'Consistent build quality and solid day-to-day reliability noted by verified buyers.',
      'Positive battery / ergonomics feedback across balanced 4-star reviews.',
    ],
    cons: [
      'Minor complaints regarding accessories and warmth after prolonged usage.',
      'Caution advised around short burst-window 5-star reviews.',
    ],
    reviews: scored,
    extraction_method: method,
    cached: false,
    generated_at: new Date().toISOString(),
    disclaimer:
      'Demo mode result. Real URL extraction and ML scoring run when connected to the FastAPI backend with VITE_USE_MOCK=false.',
  };
}

export function mockStartUrlAnalysis(url) {
  const jobId = `demo-${Date.now().toString(36)}`;
  const lower = (url || '').toLowerCase();
  const plat = _detectDemoPlatform(url);

  const isBlocked = lower.includes('blocked') || lower.includes('unsupported') || lower.includes('captcha');
  const sampleReviews = [
    { text: 'Solid build quality after three weeks of daily commute use. Battery holds up well and clamping force is comfortable.', rating: 4, date: '2026-07-12', author: 'Maya L.', verified: true, helpful_votes: 14 },
    { text: 'Good audio clarity for calls indoors, though microphone picks up background wind outdoors.', rating: 4, date: '2026-08-05', author: 'Rohan K.', verified: true, helpful_votes: 8 },
    { text: 'Case is slightly bulky for small pockets, otherwise performs reliably as described.', rating: 4, date: '2026-09-02', author: 'Elena T.', verified: true, helpful_votes: 5 },
    { text: 'BEST PRODUCT EVER!! MUST BUY NOW!! 10/10 PERFECTION!!', rating: 5, date: '2026-10-01', author: 'User881', verified: false, helpful_votes: 0, _dup: true, _burst: true },
    { text: 'BEST PRODUCT EVER!! MUST BUY NOW!! 10/10 PERFECTION!!', rating: 5, date: '2026-10-01', author: 'User882', verified: false, helpful_votes: 0, _dup: true, _burst: true },
    { text: 'Awesome must buy super good quality!!!', rating: 5, date: '2026-10-01', author: 'Guest12', verified: false, helpful_votes: 0, _burst: true },
  ];

  const product = {
    title: `${plat.name} Sample Product (Demo Preview)`,
    brand: plat.name,
    price: plat.id === 'flipkart' || plat.id === 'myntra' || plat.id === 'nykaa' || plat.id === 'meesho' ? '₹2,499' : '$129.99',
    platform: plat.name,
    platform_id: plat.id,
    platform_rating: 4.5,
    url,
  };

  const initialJob = {
    job_id: jobId,
    status: 'queued',
    url,
    step: 'fetching',
    step_label: 'Fetching reviews (Demo mode)',
    progress_pct: 25,
    fallback_required: false,
    error: null,
    report: null,
    _created_ms: Date.now(),
    _is_blocked: isBlocked,
    _report_payload: isBlocked ? null : _buildReportFromReviews(product, sampleReviews, `demo:${plat.id}`, jobId),
  };
  _saveJob(initialJob);
  return {
    job_id: jobId,
    status: 'queued',
    step: 'fetching',
    step_label: initialJob.step_label,
    progress_pct: 25,
  };
}

export function mockGetAnalysisJob(jobId) {
  const store = _loadStore();
  const job = store[jobId];
  if (!job) return null;

  const elapsed = Date.now() - (job._created_ms || 0);
  if (elapsed < 350) {
    return { ...job, status: 'processing', step: 'fetching', step_label: 'Fetching reviews', progress_pct: 25, report: null };
  }
  if (elapsed < 700) {
    return { ...job, status: 'processing', step: 'cleaning', step_label: 'Cleaning & deduplicating', progress_pct: 50, report: null };
  }
  if (elapsed < 1050) {
    return { ...job, status: 'processing', step: 'predicting', step_label: 'Running ML model & signals', progress_pct: 75, report: null };
  }
  if (job._is_blocked) {
    return {
      ...job,
      status: 'failed',
      step: 'failed',
      step_label: 'Extraction unavailable',
      progress_pct: 100,
      fallback_required: true,
      error: "We couldn't fetch reviews from this site, please paste them or upload a CSV",
      report: null,
    };
  }
  return {
    ...job,
    status: 'completed',
    step: 'completed',
    step_label: 'Completed',
    progress_pct: 100,
    report: job._report_payload,
  };
}

export function mockAnalyzeManual({ product_title = 'Pasted Product Reviews', product_url = '', pasted_text = '', reviews = null, default_rating = 5 }) {
  const jobId = `demo-manual-${Date.now().toString(36)}`;
  const items = [];
  if (Array.isArray(reviews) && reviews.length) {
    reviews.forEach((r) => items.push({ text: r.text, rating: r.rating || 5, author: r.author || 'Pasted', verified: Boolean(r.verified), date: r.date }));
  } else {
    const blocks = pasted_text.trim().split(/\n\n+/).filter(Boolean);
    const lines = blocks.length === 1 && blocks[0].includes('\n') ? blocks[0].split(/\n+/).filter(Boolean) : blocks;
    lines.forEach((txt) => items.push({ text: txt.trim(), rating: Number(default_rating) || 5, author: 'Pasted Review', verified: false }));
  }
  const report = _buildReportFromReviews(
    { title: product_title || 'Pasted Product Reviews', platform: 'Manual Input', platform_id: 'manual', url: product_url },
    items,
    'demo:manual_paste',
    jobId
  );
  _saveJob({ job_id: jobId, status: 'completed', step: 'completed', progress_pct: 100, report, _created_ms: 0, _report_payload: report });
  return { job_id: jobId, status: 'completed', report };
}
