"""Employees: server-side filtered list per upload, and detail (PRO-31; FR-021, FR-022, NFR-003, NFR-008).

Filtering, sorting and paging happen in the database; at most 500 rows per
response. `bank_account` is masked in every response.
"""

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.common import CurrentUser, get_repository, not_found, read_access
from app.api.schemas import EmployeeOut, EmployeePage
from app.api.uploads import load_upload
from app.db.repository import MAX_PAGE, EmployeeQuery, Repository

router = APIRouter(tags=["employees"])

DEFAULT_PAGE = 50
RULE_CODE = r"^[A-Z][A-Z0-9_]{0,63}$"

Classification = Literal["VERIFIED", "REVIEW_REQUIRED", "HIGH_RISK"]
ReviewStatus = Literal["OPEN", "CONFIRMED_GHOST", "CLEARED", "ESCALATED"]


@router.get("/api/uploads/{upload_id}/employees", response_model=EmployeePage)
def list_employees(
    upload_id: UUID,
    classification: Optional[Classification] = None,
    rule: Optional[str] = Query(None, pattern=RULE_CODE),
    review_status: Optional[ReviewStatus] = None,
    flagged: bool = False,
    limit: int = Query(DEFAULT_PAGE, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0),
    sort_by: Literal["row_number", "fraud_score"] = "row_number",
    sort_order: Literal["asc", "desc"] = "asc",
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    upload = load_upload(repo, upload_id)
    query = EmployeeQuery(
        limit=limit,
        offset=offset,
        classification=classification,
        rule=rule,
        review_status=review_status,
        flagged_only=flagged,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    page = repo.list_employees(upload.id, query)
    return EmployeePage(
        items=[EmployeeOut.of(e) for e in page.items], total=page.total, limit=page.limit, offset=page.offset
    )


@router.get("/api/employees/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: UUID,
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    employee = repo.get_employee(str(employee_id))
    if employee is None:
        raise not_found("Employee")
    return EmployeeOut.of(employee)
