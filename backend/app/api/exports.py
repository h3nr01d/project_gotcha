"""Payee-list export: approved/blocked CSV and its counts (PRO-54; FR-026, NFR-003, DEC-029, DEC-030).

Same filters as the employee list, so the file matches what is on screen. The CSV
is streamed a page at a time, so a 50,000-row upload is never held in memory.
Account numbers are masked; each download writes a `payee_list.exported` audit row.
"""

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.common import CurrentUser, get_repository, read_access
from app.api.employees import RULE_CODE, Classification, ReviewStatus
from app.api.uploads import load_upload
from app.db.repository import MAX_PAGE, EmployeeQuery, Repository, Upload
from app.services import audit
from app.services.payee_list import Export

router = APIRouter(tags=["exports"])


class ReasonCount(BaseModel):
    payee_status: str
    reason: str
    count: int


class PayeeListSummary(BaseModel):
    upload_id: str
    total: int
    approved: int
    blocked: int
    reasons: List[ReasonCount]


def _completed(repo: Repository, upload_id: UUID) -> Upload:
    upload = load_upload(repo, upload_id)
    if upload.status != "completed":
        # 409, as for the analysis summary: the upload exists; its results are not ready.
        raise HTTPException(status_code=409, detail=f"Payee list is not available: upload is {upload.status}")
    return upload


def _export(
    repo: Repository,
    upload: Upload,
    classification: Optional[str],
    rule: Optional[str],
    review_status: Optional[str],
    flagged: bool,
) -> Export:
    query = EmployeeQuery(
        limit=MAX_PAGE,
        classification=classification,
        rule=rule,
        review_status=review_status,
        flagged_only=flagged,
    )
    return Export(repo, upload.id, query)


def _filters(classification, rule, review_status, flagged) -> dict:
    given = {"classification": classification, "rule": rule, "review_status": review_status}
    filters = {k: v for k, v in given.items() if v is not None}
    if flagged:
        filters["flagged"] = True
    return filters


@router.get("/api/uploads/{upload_id}/payee-list.csv", response_class=StreamingResponse)
def payee_list_csv(
    upload_id: UUID,
    classification: Optional[Classification] = None,
    rule: Optional[str] = Query(None, pattern=RULE_CODE),
    review_status: Optional[ReviewStatus] = None,
    flagged: bool = False,
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    upload = _completed(repo, upload_id)
    export = _export(repo, upload, classification, rule, review_status, flagged)
    total = export.total()  # before streaming: a store failure here is a clean 500
    audit.record(
        repo,
        action="payee_list.exported",
        target_type="upload",
        target_id=upload.id,
        actor_id=user.id,
        after={"filters": _filters(classification, rule, review_status, flagged), "rows": total},
    )
    filename = f"payee-list-{upload.pay_period:%Y-%m}-{upload.id[:8]}.csv"
    return StreamingResponse(
        export.csv_chunks(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/uploads/{upload_id}/payee-list", response_model=PayeeListSummary)
def payee_list_summary(
    upload_id: UUID,
    classification: Optional[Classification] = None,
    rule: Optional[str] = Query(None, pattern=RULE_CODE),
    review_status: Optional[ReviewStatus] = None,
    flagged: bool = False,
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    """Approved and blocked counts, per reason, for the same filters as the CSV (PRO-44)."""
    upload = _completed(repo, upload_id)
    counts = _export(repo, upload, classification, rule, review_status, flagged).summary()
    return PayeeListSummary(upload_id=upload.id, **counts)
