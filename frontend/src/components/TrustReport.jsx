import React, { useMemo, useState } from 'react';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Legend,
} from 'recharts';
import {
  ExternalLink,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Star,
  Copy,
  Check,
  FileDown,
  RotateCcw,
  ThumbsUp,
  ThumbsDown,
  Search,
  Info,
  Package,
  SlidersHorizontal,
} from 'lucide-react';
import Card, { CardHeader, CardTitle, CardDescription, CardContent } from './Card';
import Badge from './Badge';
import Button from './Button';

const GRID_COLOR = '#E6ECF5';
const AXIS_COLOR = '#6B7A93';

function getTrustTone(score) {
  if (score >= 8.0) {
    return {
      color: '#2FAE7A',
      badge: 'genuine',
      textClass: 'text-tl-genuine',
      bgClass: 'bg-tl-genuine-bg',
      borderClass: 'border-tl-genuine/30',
    };
  }
  if (score >= 5.0) {
    return {
      color: '#E8A838',
      badge: 'warning',
      textClass: 'text-tl-warning',
      bgClass: 'bg-tl-warning-bg',
      borderClass: 'border-tl-warning/30',
    };
  }
  return {
    color: '#E05A5A',
    badge: 'fake',
    textClass: 'text-tl-fake',
    bgClass: 'bg-tl-fake-bg',
    borderClass: 'border-tl-fake/30',
  };
}

function TrustScoreGauge({ score = 5.0, label = 'Mixed' }) {
  const clamped = Math.min(10, Math.max(1, Number(score) || 1));
  const norm = (clamped - 1) / 9; // 0..1 across 1..10
  const radius = 78;
  const circumference = Math.PI * radius;
  const offset = circumference - norm * circumference;
  const tone = getTrustTone(clamped);

  // Semicircle from left (20,100) to right (180,100)
  const px = 100 - radius * Math.cos(norm * Math.PI);
  const py = 100 - radius * Math.sin(norm * Math.PI);

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <div className="relative w-56 h-36 flex items-center justify-center">
        <svg viewBox="0 0 200 120" className="w-full h-full overflow-visible">
          <defs>
            <linearGradient id="trustGaugeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#E05A5A" />
              <stop offset="50%" stopColor="#E8A838" />
              <stop offset="100%" stopColor="#2FAE7A" />
            </linearGradient>
          </defs>
          <path
            d="M 22 100 A 78 78 0 0 1 178 100"
            fill="none"
            stroke="#E6ECF5"
            strokeWidth="14"
            strokeLinecap="round"
          />
          <path
            d="M 22 100 A 78 78 0 0 1 178 100"
            fill="none"
            stroke="url(#trustGaugeGrad)"
            strokeWidth="14"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="transition-all duration-700 ease-out"
          />
          <text x="16" y="116" fontSize="9" fill="#94A3B8" textAnchor="middle" fontWeight="600">
            1
          </text>
          <text x="100" y="15" fontSize="9" fill="#94A3B8" textAnchor="middle" fontWeight="600">
            5.5
          </text>
          <text x="184" y="116" fontSize="9" fill="#94A3B8" textAnchor="middle" fontWeight="600">
            10
          </text>
          <circle
            cx={px}
            cy={py}
            r="7.5"
            fill={tone.color}
            stroke="#ffffff"
            strokeWidth="2.5"
            className="transition-all duration-700 ease-out"
          />
        </svg>

        <div className="absolute inset-x-0 bottom-1 flex flex-col items-center">
          <div className="flex items-baseline gap-0.5">
            <span className="text-4xl font-black tracking-tight" style={{ color: tone.color }}>
              {clamped.toFixed(1)}
            </span>
            <span className="text-sm font-semibold text-tl-muted">/10</span>
          </div>
          <Badge variant={tone.badge} size="sm" dot className="mt-1">
            {label}
          </Badge>
        </div>
      </div>
    </div>
  );
}

export function TrustReport({ report, onReset }) {
  const [filter, setFilter] = useState('all'); // all | fake | genuine
  const [search, setSearch] = useState('');
  const [copied, setCopied] = useState(false);

  const reviewsList = report?.reviews || [];
  const filteredReviews = useMemo(() => {
    const q = search.trim().toLowerCase();
    return reviewsList.filter((r) => {
      const matchFilter =
        filter === 'all' ||
        (filter === 'fake' && r.flagged) ||
        (filter === 'genuine' && !r.flagged);
      if (!matchFilter) return false;
      if (!q) return true;
      return (
        (r.text || '').toLowerCase().includes(q) ||
        (r.author || '').toLowerCase().includes(q) ||
        (r.reasons || []).join(' ').toLowerCase().includes(q)
      );
    });
  }, [reviewsList, filter, search]);

  if (!report) return null;

  const {
    product = {},
    trust_score = 5.0,
    trust_label = 'Mixed',
    verdict = '',
    original_rating = 0,
    adjusted_rating = 0,
    summary = {},
    score_breakdown = {},
    rating_distribution = [],
    reviews_over_time = [],
    pros = [],
    cons = [],
    reviews = [],
    report_id,
    is_demo = false,
    cached = false,
    extraction_method = '',
    disclaimer = '',
  } = report;

  const tone = getTrustTone(trust_score);
  const ratingDelta = parseFloat((adjusted_rating - original_rating).toFixed(2));

  const donutData = [
    { name: 'Genuine', value: summary.genuine_count || 0, color: '#2FAE7A' },
    { name: 'Suspicious', value: summary.suspicious_count || 0, color: '#E05A5A' },
  ];

  const handleCopyLink = async () => {
    const shareUrl = report_id
      ? `${window.location.origin}/report/${report_id}`
      : window.location.href;
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback
      window.prompt('Copy report link:', shareUrl);
    }
  };

  const handleDownloadPdf = () => {
    window.print();
  };

  return (
    <div className="space-y-6">
      {/* Demo Mode Banner */}
      {is_demo && (
        <div className="flex items-center justify-between gap-3 px-4 py-3 rounded-card border border-tl-warning/40 bg-tl-warning-bg text-xs sm:text-sm text-tl-text">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="w-4 h-4 text-tl-warning shrink-0" />
            <span>
              <strong className="text-tl-warning">Demo data</strong> — Running in static preview mode without a live backend. Connect FastAPI with <code className="font-mono text-xs bg-white/70 px-1.5 py-0.5 rounded">VITE_USE_MOCK=false</code> for real URL scraping and XGBoost scoring.
            </span>
          </div>
          <Badge variant="warning" size="sm">Demo data</Badge>
        </div>
      )}

      {/* Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 no-print">
        <div className="flex items-center gap-2 flex-wrap">
          <Badge variant="primary" size="sm" dot>
            {product.platform || 'Online Store'}
          </Badge>
          {extraction_method && (
            <span className="text-xs text-tl-muted font-mono bg-tl-fill border border-tl-border px-2.5 py-1 rounded-[10px]">
              via {extraction_method}{cached ? ' (cached)' : ''}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={handleCopyLink} leftIcon={copied ? Check : Copy}>
            {copied ? 'Link Copied' : 'Copy Link'}
          </Button>
          <Button variant="secondary" size="sm" onClick={handleDownloadPdf} leftIcon={FileDown}>
            Download PDF
          </Button>
          {onReset && (
            <Button variant="primary" size="sm" onClick={onReset} leftIcon={RotateCcw}>
              Analyze Another Product
            </Button>
          )}
        </div>
      </div>

      {/* Row 1: Product Card + Trust Score Gauge + Original vs Adjusted Rating */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Product Card (5 cols) */}
        <Card className="lg:col-span-5 p-5 flex flex-col justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="w-20 h-20 rounded-card border border-tl-border bg-tl-fill flex items-center justify-center overflow-hidden shrink-0">
              {product.image ? (
                <img
                  src={product.image}
                  alt={product.title || 'Product'}
                  className="w-full h-full object-contain p-1"
                />
              ) : (
                <Package className="w-8 h-8 text-tl-muted" />
              )}
            </div>
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex items-center gap-2 flex-wrap">
                <Badge variant="primary" size="sm">
                  {product.platform || 'Online Store'}
                </Badge>
                {product.brand && (
                  <span className="text-xs font-medium text-tl-muted truncate">
                    {product.brand}
                  </span>
                )}
              </div>
              <h2 className="text-base font-bold text-tl-text leading-snug line-clamp-3">
                {product.title || 'Product Review Analysis'}
              </h2>
              {product.price && (
                <p className="text-sm font-bold text-tl-accent font-mono">{product.price}</p>
              )}
            </div>
          </div>

          <div className="pt-3 border-t border-tl-border flex items-center justify-between gap-2 text-xs">
            <span className="text-tl-muted">
              Sampled <strong className="text-tl-text">{summary.total_reviews || 0}</strong> reviews
              {' · '}
              <strong className="text-tl-text">{summary.verified_count || 0}</strong> verified
            </span>
            {product.url && (
              <a
                href={product.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-tl-accent font-semibold hover:underline shrink-0"
              >
                Original Listing <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
          </div>
        </Card>

        {/* Trust Score Card (4 cols) */}
        <Card className="lg:col-span-4 p-5 flex flex-col items-center justify-between text-center">
          <span className="text-[11px] font-semibold text-tl-muted uppercase tracking-wider">
            Trust Score
          </span>
          <TrustScoreGauge score={trust_score} label={trust_label} />
          <p className="text-xs text-tl-muted leading-relaxed mt-2">{verdict}</p>
        </Card>

        {/* Original vs Adjusted Rating + Donut Summary (3 cols) */}
        <Card className="lg:col-span-3 p-5 flex flex-col justify-between gap-4">
          <div>
            <span className="text-[11px] font-semibold text-tl-muted uppercase tracking-wider block mb-3">
              Rating Integrity Check
            </span>
            <div className="grid grid-cols-2 gap-3">
              <div className="p-3 rounded-[10px] bg-tl-fill border border-tl-border text-center">
                <span className="text-[11px] text-tl-muted block">Original</span>
                <div className="flex items-center justify-center gap-1 mt-1">
                  <Star className="w-4 h-4 fill-amber-400 text-amber-400" />
                  <span className="text-xl font-bold text-tl-text font-mono">
                    {Number(original_rating).toFixed(1)}
                  </span>
                </div>
              </div>
              <div className={`p-3 rounded-[10px] border text-center ${tone.bgClass} ${tone.borderClass}`}>
                <span className="text-[11px] text-tl-muted block">Adjusted</span>
                <div className="flex items-center justify-center gap-1 mt-1">
                  <Star className="w-4 h-4 fill-amber-400 text-amber-400" />
                  <span className={`text-xl font-bold font-mono ${tone.textClass}`}>
                    {Number(adjusted_rating).toFixed(1)}
                  </span>
                </div>
              </div>
            </div>
            <p className="text-[11px] text-tl-muted mt-2 text-center">
              {ratingDelta < -0.15
                ? `Discounting suspicious reviews lowers the rating by ${Math.abs(ratingDelta).toFixed(2)}★.`
                : ratingDelta > 0.15
                ? `Suspicious negative reviews skewed the rating down by ${ratingDelta.toFixed(2)}★.`
                : 'Minimal rating distortion detected across sampled reviews.'}
            </p>
          </div>

          <div className="pt-3 border-t border-tl-border flex items-center justify-between text-xs">
            <span className="inline-flex items-center gap-1.5 text-tl-genuine font-semibold">
              <ShieldCheck className="w-4 h-4" /> {summary.genuine_count || 0} Genuine
            </span>
            <span className="inline-flex items-center gap-1.5 text-tl-fake font-semibold">
              <ShieldAlert className="w-4 h-4" /> {summary.suspicious_count || 0} Flagged
            </span>
          </div>
        </Card>
      </div>

      {/* Row 2: Explainable Score Breakdown (Model vs Signals) + Genuine vs Suspicious Donut */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <Card className="lg:col-span-7 p-5 sm:p-6">
          <CardHeader className="p-0 pb-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2">
                <SlidersHorizontal className="w-4 h-4 text-tl-accent" />
                <CardTitle>Explainable Score Breakdown</CardTitle>
              </div>
              <Badge variant="neutral" size="sm">
                {Math.round((score_breakdown.model_weight ?? 0.55) * 100)}% ML Model +{' '}
                {Math.round((score_breakdown.signals_weight ?? 0.45) * 100)}% Product Signals
              </Badge>
            </div>
            <CardDescription>
              Weighted combination of per-review classifier probabilities and product-level anomaly signals.
            </CardDescription>
          </CardHeader>

          <CardContent className="p-0 space-y-4">
            {/* Top-level Blend */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="p-3 rounded-[10px] bg-tl-fill border border-tl-border">
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-semibold text-tl-text">
                    ML Model Score ({Math.round((score_breakdown.model_weight ?? 0.55) * 100)}%)
                  </span>
                  <span className="font-mono font-bold text-tl-accent">
                    {Number(score_breakdown.model_score_10 ?? 5).toFixed(1)}/10
                  </span>
                </div>
                <div className="h-2 rounded-full bg-white overflow-hidden">
                  <div
                    className="h-full bg-tl-accent rounded-full"
                    style={{ width: `${Math.min(100, ((score_breakdown.model_score_10 || 1) / 10) * 100)}%` }}
                  />
                </div>
                <p className="text-[11px] text-tl-muted mt-1">
                  Avg. fake probability: {Math.round((score_breakdown.avg_fake_probability ?? 0) * 100)}%
                </p>
              </div>

              <div className="p-3 rounded-[10px] bg-tl-fill border border-tl-border">
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-semibold text-tl-text">
                    Product Signals Score ({Math.round((score_breakdown.signals_weight ?? 0.45) * 100)}%)
                  </span>
                  <span className="font-mono font-bold text-tl-genuine">
                    {Number(score_breakdown.signals_score_10 ?? 5).toFixed(1)}/10
                  </span>
                </div>
                <div className="h-2 rounded-full bg-white overflow-hidden">
                  <div
                    className="h-full bg-tl-genuine rounded-full"
                    style={{ width: `${Math.min(100, ((score_breakdown.signals_score_10 || 1) / 10) * 100)}%` }}
                  />
                </div>
                <p className="text-[11px] text-tl-muted mt-1">
                  Aggregated from 7 behavioral &amp; temporal checks
                </p>
              </div>
            </div>

            {/* 7 Signal Details */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-5 gap-y-2.5 pt-2">
              {(score_breakdown.signal_details || []).map((sig) => {
                const riskPct = Math.round((sig.risk_score || 0) * 100);
                const barColor =
                  riskPct >= 50 ? 'bg-tl-fake' : riskPct >= 25 ? 'bg-tl-warning' : 'bg-tl-genuine';
                return (
                  <div key={sig.key} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-tl-text font-medium truncate">{sig.label}</span>
                      <span className="font-mono text-tl-muted shrink-0 ml-2">
                        {riskPct}% risk
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-tl-fill overflow-hidden">
                      <div className={`h-full rounded-full ${barColor}`} style={{ width: `${riskPct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>

        {/* Genuine vs Suspicious Donut Chart (5 cols) */}
        <Card className="lg:col-span-5 p-5 sm:p-6 flex flex-col justify-between">
          <CardHeader className="p-0 pb-2">
            <CardTitle>Genuine vs. Suspicious Reviews</CardTitle>
            <CardDescription>Share of analyzed reviews flagged by model &amp; signals</CardDescription>
          </CardHeader>

          <CardContent className="p-0 flex-1 flex flex-col items-center justify-center">
            <div className="relative w-full h-52">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={donutData}
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={80}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {donutData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} stroke="#FFFFFF" strokeWidth={2} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E6ECF5',
                      borderRadius: '10px',
                      fontSize: '12px',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                <span className="text-2xl font-bold text-tl-text">
                  {summary.genuine_percentage ?? 0}%
                </span>
                <span className="text-[11px] text-tl-muted">Genuine</span>
              </div>
            </div>

            <div className="flex items-center justify-center gap-4 text-xs font-medium mt-2">
              <div className="flex items-center gap-1.5 bg-tl-genuine-bg/70 px-3 py-1.5 rounded-[10px]">
                <span className="w-2.5 h-2.5 rounded-full bg-[#2FAE7A]" />
                <span>Genuine:</span>
                <span className="font-mono font-bold text-tl-genuine">
                  {summary.genuine_count || 0} ({summary.genuine_percentage ?? 0}%)
                </span>
              </div>
              <div className="flex items-center gap-1.5 bg-tl-fake-bg/70 px-3 py-1.5 rounded-[10px]">
                <span className="w-2.5 h-2.5 rounded-full bg-[#E05A5A]" />
                <span>Suspicious:</span>
                <span className="font-mono font-bold text-tl-fake">
                  {summary.suspicious_count || 0} ({summary.suspicious_percentage ?? 0}%)
                </span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Row 3: Reviews Over Time + Rating Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-5 sm:p-6">
          <CardHeader className="p-0 pb-3">
            <CardTitle>Review Volume Over Time</CardTitle>
            <CardDescription>
              Tracks submission cadence and highlights suspicious activity spikes
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {reviews_over_time.length === 0 ? (
              <div className="h-56 flex items-center justify-center text-xs text-tl-muted">
                No dated reviews were provided by the source page.
              </div>
            ) : (
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={reviews_over_time} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
                    <CartesianGrid stroke={GRID_COLOR} strokeDasharray="3 3" />
                    <XAxis dataKey="period" tick={{ fill: AXIS_COLOR, fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: AXIS_COLOR, fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        border: '1px solid #E6ECF5',
                        borderRadius: '10px',
                        fontSize: '12px',
                      }}
                    />
                    <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="genuine" name="Genuine" stackId="a" fill="#2FAE7A" radius={[0, 0, 0, 0]} />
                    <Bar dataKey="suspicious" name="Suspicious Spike" stackId="a" fill="#E05A5A" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="p-5 sm:p-6">
          <CardHeader className="p-0 pb-3">
            <CardTitle>Rating Distribution</CardTitle>
            <CardDescription>Star breakdown split into genuine vs. flagged reviews</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rating_distribution} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
                  <CartesianGrid stroke={GRID_COLOR} strokeDasharray="3 3" />
                  <XAxis dataKey="stars" tick={{ fill: AXIS_COLOR, fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fill: AXIS_COLOR, fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E6ECF5',
                      borderRadius: '10px',
                      fontSize: '12px',
                    }}
                  />
                  <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="genuine" name="Genuine" stackId="r" fill="#2FAE7A" />
                  <Bar dataKey="suspicious" name="Suspicious" stackId="r" fill="#E05A5A" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Row 4: Pros & Cons extracted from genuine reviews */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <Card className="p-5 border-l-4 border-l-tl-genuine">
          <div className="flex items-center gap-2 mb-3">
            <div className="p-1.5 rounded-lg bg-tl-genuine-bg text-tl-genuine">
              <ThumbsUp className="w-4 h-4" />
            </div>
            <h3 className="text-sm font-bold text-tl-text">Pros (From Genuine Reviews)</h3>
          </div>
          <ul className="space-y-2">
            {pros.map((p, idx) => (
              <li key={idx} className="flex items-start gap-2 text-xs sm:text-sm text-tl-text leading-relaxed">
                <span className="text-tl-genuine font-bold mt-0.5">+</span>
                <span>{p}</span>
              </li>
            ))}
          </ul>
        </Card>

        <Card className="p-5 border-l-4 border-l-tl-fake">
          <div className="flex items-center gap-2 mb-3">
            <div className="p-1.5 rounded-lg bg-tl-fake-bg text-tl-fake">
              <ThumbsDown className="w-4 h-4" />
            </div>
            <h3 className="text-sm font-bold text-tl-text">Cons &amp; Concerns</h3>
          </div>
          <ul className="space-y-2">
            {cons.map((c, idx) => (
              <li key={idx} className="flex items-start gap-2 text-xs sm:text-sm text-tl-text leading-relaxed">
                <span className="text-tl-fake font-bold mt-0.5">-</span>
                <span>{c}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {/* Row 5: Analyzed & Flagged Reviews Table */}
      <Card className="p-5 sm:p-6">
        <CardHeader className="p-0 pb-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <CardTitle>Analyzed Reviews ({filteredReviews.length})</CardTitle>
              <CardDescription>
                Each review shows its ML probability and specific trust flags detected.
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2 no-print">
              <div className="flex rounded-[10px] border border-tl-border overflow-hidden text-xs font-medium">
                {[
                  { id: 'all', label: `All (${reviews.length})` },
                  { id: 'fake', label: `Flagged (${summary.suspicious_count || 0})` },
                  { id: 'genuine', label: `Genuine (${summary.genuine_count || 0})` },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setFilter(tab.id)}
                    className={`px-3 py-1.5 transition-colors ${
                      filter === tab.id
                        ? 'bg-tl-accent text-white'
                        : 'bg-tl-card text-tl-text hover:bg-tl-fill'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-2 border border-tl-border rounded-[10px] px-3 py-1.5 bg-tl-fill">
                <Search size={14} className="text-tl-muted shrink-0" />
                <input
                  type="text"
                  placeholder="Search reviews or reasons..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="bg-transparent text-xs text-tl-text placeholder-tl-muted outline-none w-44"
                />
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="p-0">
          <div className="overflow-x-auto rounded-card border border-tl-border">
            <table className="w-full text-xs">
              <thead className="bg-tl-fill">
                <tr>
                  <th className="px-4 py-3 text-left font-semibold text-tl-muted uppercase tracking-wide">
                    Review &amp; Author
                  </th>
                  <th className="px-3 py-3 text-left font-semibold text-tl-muted uppercase tracking-wide whitespace-nowrap">
                    Rating
                  </th>
                  <th className="px-3 py-3 text-left font-semibold text-tl-muted uppercase tracking-wide whitespace-nowrap">
                    Verdict
                  </th>
                  <th className="px-3 py-3 text-left font-semibold text-tl-muted uppercase tracking-wide whitespace-nowrap">
                    Fake Prob.
                  </th>
                  <th className="px-4 py-3 text-left font-semibold text-tl-muted uppercase tracking-wide">
                    Flag Reasons
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-tl-border">
                {filteredReviews.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-tl-muted">
                      No reviews match your current filter.
                    </td>
                  </tr>
                ) : (
                  filteredReviews.map((rev) => (
                    <tr key={rev.id} className="hover:bg-tl-fill/70 transition-colors align-top">
                      <td className="px-4 py-3 max-w-md space-y-1">
                        <p className="text-tl-text leading-relaxed">{rev.text}</p>
                        <div className="flex items-center gap-2 text-[11px] text-tl-muted flex-wrap">
                          <span className="font-medium text-tl-text">{rev.author || 'Anonymous'}</span>
                          {rev.date && <span>· {rev.date}</span>}
                          {rev.verified && (
                            <span className="text-tl-genuine font-semibold">· Verified Purchase</span>
                          )}
                        </div>
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap font-mono font-semibold text-amber-500">
                        {Number(rev.rating).toFixed(1)}★
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <Badge variant={rev.flagged ? 'fake' : 'genuine'} size="sm" dot>
                          {rev.flagged ? 'Suspicious' : 'Genuine'}
                        </Badge>
                      </td>
                      <td
                        className="px-3 py-3 whitespace-nowrap font-mono font-bold"
                        style={{ color: rev.fake_probability >= 0.5 ? '#E05A5A' : '#2FAE7A' }}
                      >
                        {Math.round((rev.fake_probability || 0) * 100)}%
                      </td>
                      <td className="px-4 py-3 min-w-[220px]">
                        <div className="flex flex-wrap gap-1.5">
                          {(rev.reasons || []).map((reason, i) => (
                            <span
                              key={i}
                              className={`px-2 py-0.5 rounded-[8px] text-[11px] font-medium ${
                                rev.flagged
                                  ? 'bg-tl-fake-bg text-tl-fake'
                                  : 'bg-tl-fill text-tl-muted'
                              }`}
                            >
                              {reason}
                            </span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Limitations Note */}
      <div className="p-4 rounded-card bg-tl-fill border border-tl-border text-xs text-tl-muted flex items-start gap-3">
        <Info className="w-4 h-4 text-tl-accent shrink-0 mt-0.5" />
        <div className="space-y-1 leading-relaxed">
          <p className="font-semibold text-tl-text">Limitations &amp; Methodology Note</p>
          <p>
            {disclaimer ||
              'The underlying ML model was trained on synthetic review data, live scraping may be blocked by some retail platforms (in which case you can paste reviews or upload a CSV), and all trust scores and flags are statistical estimates, not legal or definitive proof.'}
          </p>
        </div>
      </div>
    </div>
  );
}

export default TrustReport;
