import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, AlertTriangle } from 'lucide-react';
import { getAnalysisJob } from '../api';
import PageHeader from '../components/PageHeader';
import Card from '../components/Card';
import Button from '../components/Button';
import Skeleton from '../components/Skeleton';
import TrustReport from '../components/TrustReport';

export default function ReportDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [report, setReport] = useState(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        const job = await getAnalysisJob(id);
        if (!active) return;
        if (!job) {
          setError('Report not found or expired.');
        } else if (job.status === 'failed') {
          setError(job.error || 'Analysis failed for this product.');
        } else if (job.report) {
          setReport(job.report);
        } else {
          setError('Analysis is still processing. Please refresh in a moment.');
        }
      } catch (err) {
        if (active) {
          setError(err?.response?.data?.detail || 'Report not found.');
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [id]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Product Trust Report"
        subtitle={`Shareable authenticity report (${id})`}
        breadcrumbs={
          <span>
            Dashboard <span className="mx-1 text-tl-muted">/</span> Report
          </span>
        }
      />

      {loading && (
        <div className="space-y-4">
          <Skeleton variant="card" height={160} />
          <Skeleton variant="card" height={280} />
        </div>
      )}

      {!loading && error && (
        <Card className="p-8 text-center space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-tl-warning-bg text-tl-warning flex items-center justify-center mx-auto">
            <AlertTriangle className="w-6 h-6" />
          </div>
          <h3 className="text-base font-bold text-tl-text">{error}</h3>
          <Button variant="primary" size="md" onClick={() => navigate('/detect')} leftIcon={ArrowLeft}>
            Analyze a Product URL
          </Button>
        </Card>
      )}

      {!loading && report && (
        <TrustReport report={report} onReset={() => navigate('/detect')} />
      )}
    </div>
  );
}
