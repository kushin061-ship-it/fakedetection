import React, { useState, useRef, useEffect } from 'react';
import {
  Link2,
  Search,
  UploadCloud,
  FileText,
  AlertTriangle,
  CheckCircle2,
  Sparkles,
  Globe,
  Cpu,
  ShieldCheck,
  Loader2,
  ClipboardPaste,
  Download,
} from 'lucide-react';
import {
  startUrlAnalysis,
  getAnalysisJob,
  analyzeManualReviews,
  analyzeUploadedCsv,
  isMockMode,
} from '../api';
import PageHeader from '../components/PageHeader';
import Card from '../components/Card';
import Badge from '../components/Badge';
import Button from '../components/Button';
import TrustReport from '../components/TrustReport';

const SUPPORTED_PLATFORMS = [
  { id: 'amazon', name: 'Amazon', short: 'AZ', color: '#FF9900', bg: '#FFF7E6' },
  { id: 'flipkart', name: 'Flipkart', short: 'FK', color: '#2874F0', bg: '#EBF3FF' },
  { id: 'ebay', name: 'eBay', short: 'eB', color: '#E53238', bg: '#FDECEC' },
  { id: 'walmart', name: 'Walmart', short: 'WM', color: '#0071CE', bg: '#E8F4FD' },
  { id: 'aliexpress', name: 'AliExpress', short: 'AE', color: '#FF4747', bg: '#FEEDED' },
  { id: 'myntra', name: 'Myntra', short: 'MY', color: '#FF3F6C', bg: '#FFEBF0' },
  { id: 'meesho', name: 'Meesho', short: 'ME', color: '#9F2089', bg: '#F8EBF6' },
  { id: 'nykaa', name: 'Nykaa', short: 'NY', color: '#FC2779', bg: '#FFEAF2' },
  { id: 'bestbuy', name: 'Best Buy', short: 'BB', color: '#0046BE', bg: '#EAF0FC' },
  { id: 'etsy', name: 'Etsy', short: 'ET', color: '#F1641E', bg: '#FEF0E9' },
  { id: 'target', name: 'Target', short: 'TG', color: '#CC0000', bg: '#FBEAEA' },
  { id: 'generic', name: 'Shopify / WooCommerce / Any Store', short: 'WEB', color: '#3A78F2', bg: '#EEF4FF' },
];

const PROGRESS_STAGES = [
  { key: 'fetching', label: 'Fetching reviews' },
  { key: 'cleaning', label: 'Cleaning' },
  { key: 'predicting', label: 'Running model' },
  { key: 'building_report', label: 'Building report' },
];

const SAMPLE_URLS = [
  { label: 'Amazon Product', url: 'https://www.amazon.in/dp/B09XS7JWHH' },
  { label: 'Flipkart Product', url: 'https://www.flipkart.com/boat-rockerz-450/p/itm123?pid=ACC123' },
  { label: 'Best Buy Product', url: 'https://www.bestbuy.com/site/logitech-mx-master/999.p' },
];

const SAMPLE_CSV = [
  'review_text,rating,author,date,verified',
  '"Solid build quality and battery lasts 28 hours on flights.",5,Rohan,2026-08-12,true',
  '"Good audio clarity, though mic picks up wind outdoors.",4,Elena,2026-09-02,true',
  '"BEST PRODUCT EVER!! MUST BUY NOW!! 10/10!!",5,BotUser1,2026-10-01,false',
  '"BEST PRODUCT EVER!! MUST BUY NOW!! 10/10!!",5,BotUser2,2026-10-01,false',
].join('\n');

export function DetectPage() {
  const [activeTab, setActiveTab] = useState('url'); // 'url' | 'fallback'
  const [urlInput, setUrlInput] = useState('');
  const [urlError, setUrlError] = useState('');

  // Fallback paste / CSV state
  const [fallbackTitle, setFallbackTitle] = useState('');
  const [pastedText, setPastedText] = useState('');
  const [defaultRating, setDefaultRating] = useState(5);
  const [csvFile, setCsvFile] = useState(null);
  const [fallbackError, setFallbackError] = useState('');
  const fileInputRef = useRef(null);

  // Job / Progress / Report state
  const [analyzing, setAnalyzing] = useState(false);
  const [jobState, setJobState] = useState(null);
  const [report, setReport] = useState(null);
  const [blockedBanner, setBlockedBanner] = useState('');
  const pollRef = useRef(null);

  const mockActive = isMockMode();

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const stopPolling = () => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  };

  const handleAnalyzeUrl = async (e) => {
    if (e) e.preventDefault();
    const trimmed = urlInput.trim();
    if (!trimmed) {
      setUrlError('Please paste a product URL to analyze.');
      return;
    }

    setUrlError('');
    setBlockedBanner('');
    setReport(null);
    setAnalyzing(true);
    setJobState({ step: 'fetching', step_label: 'Fetching reviews...', progress_pct: 20 });

    try {
      const startRes = await startUrlAnalysis(trimmed);
      const jobId = startRes.job_id;
      setJobState(startRes);

      stopPolling();
      pollRef.current = setInterval(async () => {
        try {
          const statusRes = await getAnalysisJob(jobId);
          setJobState(statusRes);

          if (statusRes.status === 'completed' && statusRes.report) {
            stopPolling();
            setAnalyzing(false);
            setReport(statusRes.report);
          } else if (statusRes.status === 'failed') {
            stopPolling();
            setAnalyzing(false);
            const msg =
              statusRes.error ||
              "We couldn't fetch reviews from this site, please paste them or upload a CSV";
            if (statusRes.fallback_required) {
              setBlockedBanner(msg);
              setActiveTab('fallback');
            } else {
              setUrlError(msg);
            }
          }
        } catch (pollErr) {
          stopPolling();
          setAnalyzing(false);
          setUrlError(
            pollErr?.response?.data?.detail ||
              pollErr?.message ||
              'Failed to check analysis status. Make sure the backend API is running.'
          );
        }
      }, 350);
    } catch (err) {
      setAnalyzing(false);
      const detail = err?.response?.data?.detail || err?.message;
      setUrlError(
        detail ||
          (mockActive
            ? 'Could not start demo analysis.'
            : 'Could not reach the backend API at http://localhost:8000. Start FastAPI or enable demo mode.')
      );
    }
  };

  const handleFallbackAnalyze = async (e) => {
    e.preventDefault();
    setFallbackError('');
    setReport(null);

    if (!csvFile && !pastedText.trim()) {
      setFallbackError('Please paste one or more reviews OR upload a CSV/JSON file.');
      return;
    }

    setAnalyzing(true);
    setJobState({ step: 'predicting', step_label: 'Running ML model & building report...', progress_pct: 70 });

    try {
      const res = csvFile
        ? await analyzeUploadedCsv(csvFile, fallbackTitle.trim() || csvFile.name, urlInput.trim())
        : await analyzeManualReviews({
            product_title: fallbackTitle.trim() || 'Pasted Product Reviews',
            product_url: urlInput.trim(),
            pasted_text: pastedText.trim(),
            default_rating: defaultRating,
          });
      setAnalyzing(false);
      setBlockedBanner('');
      setReport(res.report);
    } catch (err) {
      setAnalyzing(false);
      setFallbackError(err?.response?.data?.detail || err?.message || 'Manual analysis failed.');
    }
  };

  const handleReset = () => {
    stopPolling();
    setReport(null);
    setJobState(null);
    setAnalyzing(false);
    setBlockedBanner('');
    setUrlError('');
    setFallbackError('');
  };

  const downloadSampleCsv = () => {
    const blob = new Blob([SAMPLE_CSV], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'sample_product_reviews.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const currentStageIdx = Math.max(
    0,
    PROGRESS_STAGES.findIndex((s) => s.key === (jobState?.step || 'fetching'))
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Product Review Analyzer"
        subtitle="Paste any online product URL to extract customer reviews, detect fake patterns with XGBoost, and generate an explainable trust report."
        badge={
          <Badge variant={mockActive ? 'warning' : 'primary'} dot size="sm">
            {mockActive ? 'Demo Mode' : 'Live Backend'}
          </Badge>
        }
        breadcrumbs={
          <span>
            Dashboard <span className="mx-1 text-tl-muted">/</span> Detect
          </span>
        }
      />

      {!report && (
        <>
          {mockActive && (
            <div className="flex items-center gap-2.5 px-4 py-2.5 rounded-card border border-tl-warning/30 bg-tl-warning-bg text-xs text-tl-text">
              <AlertTriangle className="w-4 h-4 text-tl-warning shrink-0" />
              <span>
                <strong>Demo data mode</strong> is active (`VITE_USE_MOCK=true`). Run the local FastAPI backend with{' '}
                <code className="font-mono bg-white/70 px-1 rounded">VITE_USE_MOCK=false</code> for real URL scraping and XGBoost scoring.
              </span>
            </div>
          )}

          {/* Hero URL Box Card */}
          <Card className="p-6 sm:p-8 space-y-6">
            <div className="max-w-3xl space-y-2">
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-tl-accent bg-tl-accent-bg px-3 py-1 rounded-full">
                <Sparkles className="w-3.5 h-3.5" />
                Platform-Agnostic Trust Analysis
              </div>
              <h2 className="text-xl sm:text-2xl font-bold text-tl-text">
                Check if a product&apos;s reviews are genuine before you buy
              </h2>
              <p className="text-sm text-tl-muted">
                Supports major marketplaces plus any Shopify, WooCommerce, or store page using structured schema and smart DOM extraction.
              </p>
            </div>

            {/* Mode Tabs */}
            <div className="flex items-center gap-2 border-b border-tl-border pb-3">
              <button
                type="button"
                onClick={() => setActiveTab('url')}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-[10px] text-xs sm:text-sm font-semibold transition-all ${
                  activeTab === 'url'
                    ? 'bg-tl-accent-bg text-tl-accent border border-tl-accent/30'
                    : 'text-tl-muted hover:bg-tl-fill'
                }`}
              >
                <Link2 className="w-4 h-4" />
                Analyze Product URL
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('fallback')}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-[10px] text-xs sm:text-sm font-semibold transition-all ${
                  activeTab === 'fallback'
                    ? 'bg-tl-accent-bg text-tl-accent border border-tl-accent/30'
                    : 'text-tl-muted hover:bg-tl-fill'
                }`}
              >
                <ClipboardPaste className="w-4 h-4" />
                Paste reviews / Upload CSV
              </button>
            </div>

            {blockedBanner && (
              <div className="flex items-start gap-3 p-4 rounded-card border border-tl-warning/40 bg-tl-warning-bg text-sm text-tl-text">
                <AlertTriangle className="w-5 h-5 text-tl-warning shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold text-tl-text">{blockedBanner}</p>
                  <p className="text-xs text-tl-muted mt-1">
                    Some retail sites block automated requests or use anti-bot protection. Paste copied reviews below or upload a CSV file to run the full ML trust report.
                  </p>
                </div>
              </div>
            )}

            {/* Tab 1: URL Input */}
            {activeTab === 'url' && (
              <form onSubmit={handleAnalyzeUrl} className="space-y-4">
                <div className="flex flex-col sm:flex-row gap-3">
                  <div className="relative flex-1">
                    <Link2 className="w-4 h-4 text-tl-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={urlInput}
                      onChange={(e) => {
                        setUrlInput(e.target.value);
                        if (urlError) setUrlError('');
                      }}
                      placeholder="Paste product URL (e.g. https://www.amazon.in/dp/B09XS7JWHH or any store URL)"
                      className="w-full pl-10 pr-4 py-3 rounded-[10px] border border-tl-border bg-tl-fill text-sm text-tl-text placeholder:text-tl-muted outline-none focus:border-tl-accent focus:ring-1 focus:ring-tl-accent"
                    />
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    size="lg"
                    isLoading={analyzing}
                    loadingText="Analyzing..."
                    leftIcon={Search}
                    className="sm:w-44 shrink-0"
                  >
                    Analyze
                  </Button>
                </div>

                {urlError && (
                  <div className="flex items-center justify-between gap-3 p-3 rounded-[10px] bg-tl-fake-bg border border-tl-fake/20 text-xs text-tl-fake font-medium">
                    <span>{urlError}</span>
                    <button
                      type="button"
                      onClick={() => setActiveTab('fallback')}
                      className="underline font-semibold shrink-0"
                    >
                      Switch to Paste / CSV
                    </button>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-tl-muted font-medium">Try URL:</span>
                  {SAMPLE_URLS.map((s) => (
                    <button
                      key={s.url}
                      type="button"
                      onClick={() => {
                        setUrlInput(s.url);
                        setUrlError('');
                      }}
                      className="px-2.5 py-1 rounded-[8px] border border-tl-border bg-tl-fill text-tl-text hover:border-tl-accent hover:text-tl-accent transition-colors"
                    >
                      {s.label}
                    </button>
                  ))}
                  {mockActive && (
                    <button
                      type="button"
                      onClick={() => {
                        setUrlInput('https://blocked-store.example.com/item/123');
                        setUrlError('');
                      }}
                      className="px-2.5 py-1 rounded-[8px] border border-tl-warning/30 bg-tl-warning-bg text-tl-warning hover:opacity-80 transition-opacity"
                    >
                      Test Blocked Fallback
                    </button>
                  )}
                </div>
              </form>
            )}

            {/* Tab 2: Fallback Paste Reviews / Upload CSV */}
            {activeTab === 'fallback' && (
              <form onSubmit={handleFallbackAnalyze} className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-semibold text-tl-text block mb-1">
                      Product Name <span className="text-tl-muted font-normal">(optional)</span>
                    </label>
                    <input
                      type="text"
                      value={fallbackTitle}
                      onChange={(e) => setFallbackTitle(e.target.value)}
                      placeholder="e.g. Sony WH-1000XM5 Headphones"
                      className="w-full px-3 py-2 rounded-[10px] border border-tl-border bg-tl-fill text-xs text-tl-text outline-none focus:border-tl-accent"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-semibold text-tl-text block mb-1">
                      Default Star Rating for Pasted Text
                    </label>
                    <select
                      value={defaultRating}
                      onChange={(e) => setDefaultRating(Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-[10px] border border-tl-border bg-tl-fill text-xs text-tl-text outline-none focus:border-tl-accent"
                    >
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={n}>
                          {n} Star{n > 1 ? 's' : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label className="text-xs font-semibold text-tl-text block mb-1">
                    Paste Reviews (separate reviews by blank lines or one per line)
                  </label>
                  <textarea
                    rows={5}
                    value={pastedText}
                    onChange={(e) => {
                      setPastedText(e.target.value);
                      if (e.target.value) setCsvFile(null);
                    }}
                    placeholder={'Paste customer reviews here...\n\nSeparate multiple reviews with blank lines or newlines.'}
                    className="w-full p-3 rounded-[10px] border border-tl-border bg-tl-fill text-sm text-tl-text placeholder:text-tl-muted outline-none focus:border-tl-accent resize-y"
                  />
                </div>

                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-card border border-dashed border-tl-border bg-tl-fill/60">
                  <div className="flex items-center gap-3">
                    <UploadCloud className="w-6 h-6 text-tl-accent shrink-0" />
                    <div>
                      <p className="text-xs font-semibold text-tl-text">
                        {csvFile ? `Selected: ${csvFile.name}` : 'Or upload a CSV / JSON file of reviews'}
                      </p>
                      <p className="text-[11px] text-tl-muted">
                        Columns: review_text (required), rating, author, date, verified
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={downloadSampleCsv}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-[8px] border border-tl-border bg-tl-card text-xs text-tl-text hover:bg-tl-fill"
                    >
                      <Download className="w-3.5 h-3.5" /> Sample CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-[8px] border border-tl-accent/40 bg-tl-accent-bg text-xs font-semibold text-tl-accent"
                    >
                      <FileText className="w-3.5 h-3.5" /> Choose File
                    </button>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".csv,.json"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) {
                          setCsvFile(f);
                          setPastedText('');
                        }
                      }}
                    />
                  </div>
                </div>

                {fallbackError && (
                  <p className="text-xs text-tl-fake font-medium">{fallbackError}</p>
                )}

                <Button
                  type="submit"
                  variant="primary"
                  size="md"
                  isLoading={analyzing}
                  loadingText="Analyzing Reviews..."
                  leftIcon={Sparkles}
                >
                  Analyze Pasted / Uploaded Reviews
                </Button>
              </form>
            )}

            {/* Progress Steps while Analyzing */}
            {analyzing && (
              <div className="p-5 rounded-card border border-tl-accent/30 bg-tl-accent-bg/40 space-y-4">
                <div className="flex items-center justify-between text-xs font-semibold text-tl-text">
                  <span className="flex items-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin text-tl-accent" />
                    {jobState?.step_label || 'Analyzing reviews...'}
                  </span>
                  <span className="font-mono text-tl-accent">{jobState?.progress_pct || 25}%</span>
                </div>

                <div className="h-2 rounded-full bg-white overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-[#3A78F2] to-[#74A6FF] transition-all duration-500"
                    style={{ width: `${jobState?.progress_pct || 25}%` }}
                  />
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {PROGRESS_STAGES.map((stage, idx) => {
                    const done = idx < currentStageIdx;
                    const active = idx === currentStageIdx;
                    return (
                      <div
                        key={stage.key}
                        className={`flex items-center gap-1.5 px-2.5 py-2 rounded-[10px] text-xs font-medium border ${
                          done
                            ? 'bg-tl-genuine-bg text-tl-genuine border-tl-genuine/20'
                            : active
                            ? 'bg-white text-tl-accent border-tl-accent/40 shadow-sm'
                            : 'bg-white/60 text-tl-muted border-tl-border'
                        }`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                        <span className="truncate">{stage.label}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </Card>

          {/* Supported Platforms Strip */}
          <Card className="p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h3 className="text-sm font-bold text-tl-text">Supported Shopping Platforms</h3>
                <p className="text-xs text-tl-muted">
                  Dedicated adapters for major marketplaces + automatic structured-data &amp; heuristic support for any store.
                </p>
              </div>
              <Badge variant="neutral" size="sm">11 Adapters + Generic Store Fallback</Badge>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5">
              {SUPPORTED_PLATFORMS.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center gap-2.5 p-2.5 rounded-[10px] border border-tl-border bg-tl-card hover:bg-tl-fill transition-colors"
                >
                  <span
                    className="w-7 h-7 rounded-lg flex items-center justify-center text-[11px] font-extrabold shrink-0"
                    style={{ backgroundColor: p.bg, color: p.color }}
                  >
                    {p.short}
                  </span>
                  <span className="text-xs font-semibold text-tl-text truncate">{p.name}</span>
                </div>
              ))}
            </div>
          </Card>

          {/* How It Works */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              {
                icon: Globe,
                step: '1. Paste Any Product URL',
                desc: 'We normalize tracking parameters, follow short links (amzn.to, fkrt.it), and extract reviews via platform adapters or schema.org/DOM heuristics.',
              },
              {
                icon: Cpu,
                step: '2. ML Model + Signal Scoring',
                desc: 'Each review runs through our trained XGBoost pipeline, combined with product-level checks for bursts, duplicates, unverified bias, and rating skew.',
              },
              {
                icon: ShieldCheck,
                step: '3. Actionable Trust Report',
                desc: 'Inspect the 1–10 Trust Score, Adjusted Rating, genuine pros & cons, timeline spikes, and exact flags — or copy and export as PDF.',
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Card key={item.step} className="p-5 space-y-2">
                  <div className="w-9 h-9 rounded-xl bg-tl-accent-bg text-tl-accent flex items-center justify-center">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h4 className="text-sm font-bold text-tl-text">{item.step}</h4>
                  <p className="text-xs text-tl-muted leading-relaxed">{item.desc}</p>
                </Card>
              );
            })}
          </div>
        </>
      )}

      {/* Inline Full Report */}
      {report && <TrustReport report={report} onReset={handleReset} />}
    </div>
  );
}

export default DetectPage;
