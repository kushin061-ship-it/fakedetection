"""Job store and background runner for asynchronous URL and fallback product analysis."""

import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.product_analyzer import analyze_product_reviews
from extractors import ExtractionError, fetch_reviews

PROGRESS_STEPS = [
    {"key": "fetching", "label": "Fetching reviews", "pct": 25},
    {"key": "cleaning", "label": "Cleaning & deduplicating", "pct": 50},
    {"key": "predicting", "label": "Running ML model & signals", "pct": 75},
    {"key": "building_report", "label": "Building trust report", "pct": 95},
]


class AnalysisJobManager:
    """Thread-safe in-memory store for /api/analyze jobs (shareable at /report/:id)."""

    def __init__(self, max_jobs: int = 200):
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self.max_jobs = max_jobs

    def create_job(self, url: str = "", source: str = "url") -> str:
        job_id = uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        job = {
            "job_id": job_id,
            "status": "queued",  # queued | processing | completed | failed
            "source": source,
            "url": url,
            "step": "fetching",
            "step_label": "Fetching reviews",
            "progress_pct": 10,
            "fallback_required": False,
            "error": None,
            "report": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            if len(self._jobs) >= self.max_jobs:
                oldest_id = next(iter(self._jobs))
                del self._jobs[oldest_id]
            self._jobs[job_id] = job
        return job_id

    def update_job(self, job_id: str, **fields: Any) -> None:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            job["updated_at"] = now

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return deepcopy(job) if job else None

    def run_url_job(self, job_id: str, url: str, max_reviews: Optional[int] = None) -> None:
        """Execute full URL extraction -> cleaning -> ML scoring -> report building."""
        try:
            self.update_job(
                job_id,
                status="processing",
                step="fetching",
                step_label="Fetching reviews",
                progress_pct=25,
            )
            extracted = fetch_reviews(url, max_reviews=max_reviews)

            self.update_job(
                job_id,
                step="cleaning",
                step_label="Cleaning & validating reviews",
                progress_pct=50,
            )

            self.update_job(
                job_id,
                step="predicting",
                step_label="Running ML model & product signals",
                progress_pct=75,
            )
            report = analyze_product_reviews(
                product=extracted["product"],
                reviews=extracted["reviews"],
                extraction_method=extracted.get("extraction_method", "unknown"),
                cached=bool(extracted.get("cached", False)),
            )

            self.update_job(
                job_id,
                step="building_report",
                step_label="Building trust report",
                progress_pct=95,
            )
            report["report_id"] = job_id

            self.update_job(
                job_id,
                status="completed",
                step="completed",
                step_label="Completed",
                progress_pct=100,
                report=report,
            )
        except ExtractionError as exc:
            self.update_job(
                job_id,
                status="failed",
                step="failed",
                step_label="Extraction blocked or unavailable",
                progress_pct=100,
                fallback_required=(exc.code in {"site_blocked", "no_reviews_found", "http_error", "network_error"}),
                error=exc.message,
            )
        except Exception as exc:
            self.update_job(
                job_id,
                status="failed",
                step="failed",
                step_label="Analysis failed",
                progress_pct=100,
                fallback_required=True,
                error=f"Analysis failed: {str(exc)}",
            )

    def run_manual_sync(
        self,
        product: Dict[str, Any],
        reviews: List[Dict[str, Any]],
        source_method: str = "manual_input",
    ) -> Dict[str, Any]:
        """Run analysis synchronously on pasted/CSV reviews and store under a shareable job_id."""
        job_id = self.create_job(url=product.get("url") or "", source=source_method)
        report = analyze_product_reviews(
            product=product,
            reviews=reviews,
            extraction_method=source_method,
            cached=False,
        )
        report["report_id"] = job_id
        self.update_job(
            job_id,
            status="completed",
            step="completed",
            step_label="Completed",
            progress_pct=100,
            report=report,
        )
        return {"job_id": job_id, "status": "completed", "report": report}


analysis_job_manager = AnalysisJobManager()
