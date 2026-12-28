"""Employees: filtered list per upload, detail, and review (PRO-31, PRO-38; FR-021 to FR-024, NFR-003, NFR-008).

Filtering, sorting and paging happen in the database; at most 500 rows per
response. `bank_account` is masked in every response. A review changes the
status only if it is still what the reviewer saw, and its audit row is written
in the same transaction; the review history is read back from the audit log.
"""

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.common import CurrentUser, get_repository, not_found, read_access
from app.api.schemas import (
    EmployeeOut,
    EmployeePage,
    ReasonCodeOut,
    ReasonCodesOut,
    ReviewEntryOut,
    ReviewHistory,
    ReviewIn,
)
from app.api.uploads import load_upload
from app.db.repository import MAX_PAGE, EmployeeQuery, Repository, StoredEmployee, utc_now
from app.deps import require_role
from app.services import audit, review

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


review_access = require_role(*sorted(review.REVIEW_ROLES))


def _load(repo: Repository, employee_id: UUID) -> StoredEmployee:
    employee = repo.get_employee(str(employee_id))
    if employee is None:
        raise not_found("Employee")
    return employee


def _invalid(field: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail=[{"loc": ["body", field], "msg": message, "type": "value_error"}])


@router.get("/api/review/reason-codes", response_model=ReasonCodesOut)
def reason_codes(user: CurrentUser = Depends(read_access)):
    """The fixed reason codes for each review decision (PRO-53), for the review form."""
    return ReasonCodesOut(
        statuses={
            status: [ReasonCodeOut(code=code, label=label) for code, label in codes]
            for status, codes in review.REASON_CODES.items()
        }
    )


@router.patch("/api/employees/{employee_id}/review", response_model=EmployeeOut)
def review_employee(
    employee_id: UUID,
    body: ReviewIn,
    user: CurrentUser = Depends(review_access),
    repo: Repository = Depends(get_repository),
):
    """Set a case's review status with a mandatory note (FR-024); audited as `employee.reviewed`."""
    try:
        note = review.clean_note(body.note)
    except ValueError as exc:
        raise _invalid("note", str(exc)) from None
    reason_problem = review.check_reason(body.status, body.reason_code)
    if reason_problem:
        raise _invalid("reason_code", reason_problem)

    employee = _load(repo, employee_id)
    if employee.review_status != body.expected_status:
        raise HTTPException(status_code=409, detail="The case was changed by someone else; reload it and try again")
    refusal = review.check(employee.review_status, body.status, user.roles)
    if refusal:
        raise HTTPException(status_code=refusal.status_code, detail=refusal.detail)

    reviewed_at = utc_now()
    entry = audit.build(
        action="employee.reviewed",
        target_type="employee",
        target_id=employee.id,
        actor_id=user.id,
        before={
            "review_status": employee.review_status,
            "review_reason": employee.review_reason,
            "review_note": employee.review_note,
        },
        after={
            "review_status": body.status,
            "review_reason": body.reason_code,
            "review_note": note,
            "reviewed_at": reviewed_at.isoformat(),
        },
    )
    applied = repo.review_employee(
        employee.id, employee.review_status, body.status, body.reason_code, note, user.id, reviewed_at, entry
    )
    if not applied:  # changed between the read and the write
        raise HTTPException(status_code=409, detail="The case was changed by someone else; reload it and try again")
    return EmployeeOut.of(_load(repo, employee_id))


@router.get("/api/employees/{employee_id}/reviews", response_model=ReviewHistory)
def review_history(
    employee_id: UUID,
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    """Every review decision on a case, oldest first, from the audit log (FR-024, FR-044)."""
    employee = _load(repo, employee_id)
    entries = repo.list_audit("employee", employee.id or str(employee_id), "employee.reviewed")
    return ReviewHistory(items=[ReviewEntryOut.of(a) for a in entries])
