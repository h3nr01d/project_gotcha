"""Analysis summary for one upload (PRO-31; FR-013, FR-020, DEC-024)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.common import CurrentUser, get_repository, read_access
from app.api.schemas import AnalysisOut
from app.api.uploads import load_upload
from app.db.repository import Repository

router = APIRouter(prefix="/api/uploads", tags=["analysis"])


@router.get("/{upload_id}/analysis", response_model=AnalysisOut)
def get_analysis(
    upload_id: UUID,
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    upload = load_upload(repo, upload_id)
    summary = repo.get_summary(upload.id) if upload.status == "completed" else None
    if summary is None:
        # 409, not 404: the upload exists, its analysis is not ready (or failed).
        raise HTTPException(status_code=409, detail=f"Analysis is not available: upload is {upload.status}")
    return AnalysisOut.of(summary)
