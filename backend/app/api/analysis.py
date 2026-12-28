"""Analysis summary and network graph for one upload (PRO-31, PRO-39; FR-013, FR-020, FR-025, DEC-024)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.common import CurrentUser, get_repository, read_access
from app.api.schemas import AnalysisOut, NetworkOut
from app.api.uploads import load_upload
from app.db.repository import Repository, StoredEmployee
from app.domain import network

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


DEFAULT_COMPONENTS = 50
MAX_COMPONENTS = 200


def _member(e: StoredEmployee) -> network.Member:
    return network.Member(
        employee_id=str(e.id),
        record=e.row.to_record(),
        classification=e.classification,
        fraud_score=e.fraud_score,
        review_status=e.review_status,
        rules=tuple(e.rules),
        bank_name=e.row.bank_name,
    )


@router.get("/{upload_id}/network", response_model=NetworkOut)
def get_network(
    upload_id: UUID,
    include_unflagged: bool = False,
    limit: int = Query(DEFAULT_COMPONENTS, ge=1, le=MAX_COMPONENTS),
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    """Records linked by a shared account or biometric ID, largest groups first (FR-025).

    Accounts are masked and biometric values are never sent (NFR-003, DEC-030).
    """
    upload = load_upload(repo, upload_id)
    if upload.status != "completed":
        raise HTTPException(status_code=409, detail=f"Network is not available: upload is {upload.status}")
    members = [_member(e) for e in repo.all_employees(upload.id)]
    graph = network.build_graph(members, include_unflagged=include_unflagged, limit=limit)
    return NetworkOut.of(upload.id, include_unflagged, graph)
