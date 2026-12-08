"""URL-based and fallback manual product review analysis endpoints."""

import io
import json as py_json
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.services.analysis_jobs import analysis_job_manager
from app.services.artifacts import artifact_manager
from extractors import InvalidURLError, list_supported_platforms, validate_url
from extractors.parsing import normalize_review_dict

router = APIRouter()


class AnalyzeURLRequest(BaseModel):
    url: str = Field(..., description="Product URL to fetch and analyze")
    max_reviews: Optional[int] = Field(None, ge=1, le=500, description="Optional max reviews override")


class ManualReviewInput(BaseModel):
    text: str
    rating: Optional[float] = 5.0
    date: Optional[str] = None
    author: Optional[str] = "Anonymous"
    verified: Optional[bool] = False
    helpful_votes: Optional[int] = 0


class AnalyzeManualRequest(BaseModel):
    product_title: Optional[str] = "Manual Review Analysis"
    product_url: Optional[str] = ""
    platform: Optional[str] = "Manual Input"
    reviews: Optional[List[ManualReviewInput]] = None
    pasted_text: Optional[str] = None
    default_rating: Optional[float] = 5.0


@router.get("/analyze/platforms")
async def get_supported_platforms() -> Dict[str, Any]:
    """Return dedicated platform adapters registered in the extraction layer."""
    return {"platforms": list_supported_platforms()}


@router.post("/analyze")
async def start_url_analysis(
    req: AnalyzeURLRequest,
    background_tasks: BackgroundTasks,
) -> Dict[str, Any]:
    """Validate URL, enqueue background extraction + ML analysis job, and return job_id."""
    artifact_manager.ensure_loaded()
    try:
        validated_url = validate_url(req.url)
    except InvalidURLError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=exc.message,
        ) from exc

    job_id = analysis_job_manager.create_job(url=validated_url, source="url")
    background_tasks.add_task(analysis_job_manager.run_url_job, job_id, validated_url, req.max_reviews)
    job = analysis_job_manager.get_job(job_id)
    return {
        "job_id": job_id,
        "status": job["status"],
        "step": job["step"],
        "step_label": job["step_label"],
        "progress_pct": job["progress_pct"],
    }


@router.post("/analyze/manual")
async def analyze_manual_reviews(req: AnalyzeManualRequest) -> Dict[str, Any]:
    """Analyze pasted reviews (separated by blank lines or newlines) or structured review list."""
    artifact_manager.ensure_loaded()

    parsed_reviews: List[Dict[str, Any]] = []
    if req.reviews:
        for item in req.reviews:
            norm = normalize_review_dict(item.model_dump())
            if norm:
                parsed_reviews.append(norm)
    elif req.pasted_text and req.pasted_text.strip():
        raw_text = req.pasted_text.strip()
        # Split on double newlines if present, otherwise per non-empty line
        blocks = [b.strip() for b in raw_text.split("\n\n") if b.strip()]
        if len(blocks) == 1 and "\n" in blocks[0]:
            blocks = [line.strip() for line in blocks[0].splitlines() if line.strip()]
        for block in blocks:
            norm = normalize_review_dict(
                {
                    "text": block,
                    "rating": req.default_rating or 5.0,
                    "author": "Pasted Review",
                    "verified": False,
                }
            )
            if norm:
                parsed_reviews.append(norm)

    if not parsed_reviews:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide at least one review text (minimum 3 characters).",
        )

    product = {
        "title": (req.product_title or "").strip() or "Pasted Product Reviews",
        "platform": (req.platform or "").strip() or "Manual Input",
        "platform_id": "manual",
        "url": (req.product_url or "").strip(),
    }
    return analysis_job_manager.run_manual_sync(
        product=product,
        reviews=parsed_reviews,
        source_method="manual_paste",
    )


@router.post("/analyze/upload")
async def analyze_uploaded_csv(
    file: UploadFile = File(...),
    product_title: str = Form("Uploaded Product Reviews"),
    product_url: str = Form(""),
) -> Dict[str, Any]:
    """Analyze an uploaded CSV or JSON file of reviews into the full Trust Report format."""
    artifact_manager.ensure_loaded()

    filename = file.filename or "reviews.csv"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in {".csv", ".json"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Please upload a .csv or .json file.",
        )

    contents = await file.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded file exceeds 10 MB limit.",
        )

    try:
        if ext == ".csv":
            df = pd.read_csv(io.BytesIO(contents))
        else:
            raw = py_json.loads(contents.decode("utf-8"))
            if isinstance(raw, dict):
                for key in ("reviews", "data", "records", "items"):
                    if isinstance(raw.get(key), list):
                        raw = raw[key]
                        break
            if not isinstance(raw, list):
                raise ValueError("JSON file must contain a list of reviews.")
            df = pd.DataFrame(raw)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not parse uploaded file: {str(exc)}",
        ) from exc

    if len(df) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file has no review rows.",
        )

    col_map = {}
    for col in df.columns:
        norm = str(col).strip().lower().replace(" ", "_")
        if norm in {"review_text", "text", "review", "content", "review_body"}:
            col_map[col] = "text"
        elif norm in {"rating", "stars", "star_rating", "score"}:
            col_map[col] = "rating"
        elif norm in {"reviewer_id", "user_id", "author", "author_id", "reviewer"}:
            col_map[col] = "author"
        elif norm in {"date", "review_date", "timestamp", "created_at"}:
            col_map[col] = "date"
        elif norm in {"verified", "verified_purchase", "is_verified"}:
            col_map[col] = "verified"
        elif norm in {"helpful_votes", "helpful", "upvotes"}:
            col_map[col] = "helpful_votes"

    df = df.rename(columns=col_map)
    if "text" not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required 'review_text' or 'text' column. Found: {list(df.columns)}",
        )

    parsed_reviews: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        norm = normalize_review_dict(
            {
                "text": row.get("text"),
                "rating": row.get("rating", 5.0),
                "author": row.get("author", "CSV Reviewer"),
                "date": row.get("date"),
                "verified": bool(row.get("verified", False)) if "verified" in df.columns else False,
                "helpful_votes": row.get("helpful_votes", 0) if "helpful_votes" in df.columns else 0,
            }
        )
        if norm:
            parsed_reviews.append(norm)

    if not parsed_reviews:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid review texts found in uploaded file.",
        )

    product = {
        "title": product_title.strip() or filename,
        "platform": "CSV Upload",
        "platform_id": "csv_upload",
        "url": product_url.strip(),
    }
    return analysis_job_manager.run_manual_sync(
        product=product,
        reviews=parsed_reviews[:500],
        source_method="csv_upload",
    )


@router.get("/analyze/{job_id}")
async def get_analysis_status(job_id: str) -> Dict[str, Any]:
    """Poll job status, progress steps, error fallback flag, or completed trust report."""
    job = analysis_job_manager.get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis job '{job_id}' was not found.",
        )
    return job
