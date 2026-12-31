"""Uploads: create, list, status (PRO-31; FR-001 to FR-005, FR-044, NFR-011).

POST stores the parsed rows, audits `upload.created` and queues analysis in the
background, then answers 202. Reading an upload's status recovers it if its
job was stranded (expired lease, or queued too long), per FR-005.
"""

# No `from __future__ import annotations`: the rate-limit decorator wraps create_upload,
# and FastAPI could not resolve string annotations through the wrapper.

import logging
import re
from datetime import date, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile

from app.api.common import CurrentUser, get_job_runner, get_repository, not_found, read_access, upload_access
from app.api.errors import error_response
from app.api.schemas import IssueOut, UploadCreated, UploadOut, UploadPage
from app.config import get_settings
from app.db.repository import Repository, Upload, utc_now
from app.deps import UPLOAD_LIMIT, limiter
from app.domain.parsing import BankDirectory, UploadRejected, UploadTooLarge, parse_payroll, read_within_limit
from app.services import audit
from app.services.jobs import JobRunner, as_of_for

logger = logging.getLogger("gotcha.uploads")

router = APIRouter(prefix="/api/uploads", tags=["uploads"])

READ_CHUNK = 64 * 1024
MAX_FILENAME = 255
UPLOAD_PAGE_MAX = 100
_PAY_PERIOD = re.compile(r"^\d{4}-\d{2}-01$")
WARNING_COUNTS = ("unknown_bank", "inactive_bank", "zero_salary", "future_employment_date")  # quality keys


def parse_pay_period(value: str) -> date:
    """`YYYY-MM-01` (DEC-026), else 422 with the field named but not echoed."""
    problem = HTTPException(
        status_code=422,
        detail=[
            {
                "loc": ["body", "pay_period"],
                "msg": "pay_period must be the first day of a month, as YYYY-MM-01",
                "type": "value_error",
            }
        ],
    )
    if not _PAY_PERIOD.match(value.strip()):
        raise problem
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise problem from None


def safe_filename(name: Optional[str]) -> str:
    """Base name only (no client path), control characters removed, length capped."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = "".join(ch for ch in base if ch.isprintable()).strip()
    return (base or "upload.csv")[:MAX_FILENAME]


def needs_recovery(upload: Upload, lease_seconds: int) -> bool:
    """A job nobody is running: lease expired, or queued for longer than one lease."""
    now = utc_now()
    if upload.status == "processing":
        return upload.lease_expires_at is not None and upload.lease_expires_at < now
    if upload.status == "queued":
        return upload.created_at is not None and upload.created_at < now - timedelta(seconds=lease_seconds)
    return False


@router.post("", status_code=202, response_model=UploadCreated)
@limiter.limit(UPLOAD_LIMIT)
def create_upload(
    request: Request,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    pay_period: str = Form(...),
    user: CurrentUser = Depends(upload_access),
    repo: Repository = Depends(get_repository),
    runner: JobRunner = Depends(get_job_runner),
):
    period = parse_pay_period(pay_period)
    settings = get_settings()
    try:
        data = read_within_limit(iter(lambda: file.file.read(READ_CHUNK), b""), settings.max_upload_bytes)
    except UploadTooLarge:
        return error_response(request, 413, f"The file is larger than {settings.max_upload_mb} MB")

    try:
        parsed = parse_payroll(data, as_of_for(period), BankDirectory(repo.list_banks()))
    except UploadRejected as rejected:
        return error_response(
            request,
            400,
            f"The file was not accepted: {rejected.total_errors} problem(s) found",
            errors=[IssueOut.of(i).model_dump() for i in rejected.errors],
            total_errors=rejected.total_errors,
        )

    upload = repo.create_upload(safe_filename(file.filename), period, parsed.rows, parsed.columns, created_by=user.id)
    audit.record(
        repo,
        action="upload.created",
        target_type="upload",
        target_id=upload.id,
        actor_id=user.id,
        after={
            "pay_period": period.isoformat(),
            "total_rows": upload.total_rows,
            "warnings": sum(parsed.quality.get(k, 0) for k in WARNING_COUNTS),
            "dropped_columns": len(parsed.dropped_columns),
        },
    )
    runner.enqueue(upload.id, background.add_task)
    logger.info("upload %s: %d rows queued", upload.id, upload.total_rows)
    return UploadCreated(
        **UploadOut.of(upload).model_dump(),
        warnings=[IssueOut.of(w) for w in parsed.warnings],
        quality=dict(parsed.quality),
        dropped_columns=list(parsed.dropped_columns),
    )


@router.get("", response_model=UploadPage)
def list_uploads(
    limit: int = Query(20, ge=1, le=UPLOAD_PAGE_MAX),
    offset: int = Query(0, ge=0),
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
):
    items, total = repo.list_uploads(limit, offset)
    return UploadPage(items=[UploadOut.of(u) for u in items], total=total, limit=limit, offset=offset)


@router.get("/{upload_id}", response_model=UploadOut)
def get_upload(
    upload_id: UUID,
    background: BackgroundTasks,
    user: CurrentUser = Depends(read_access),
    repo: Repository = Depends(get_repository),
    runner: JobRunner = Depends(get_job_runner),
):
    upload = repo.get_upload(str(upload_id))
    if upload is None:
        raise not_found("Upload")
    if needs_recovery(upload, runner.lease_seconds):
        # Requeue or fail it now, so the response shows the new state; the run itself goes to the background.
        runner.recover(background.add_task)
        upload = repo.get_upload(str(upload_id)) or upload
    return UploadOut.of(upload)


def load_upload(repo: Repository, upload_id: UUID) -> Upload:
    upload = repo.get_upload(str(upload_id))
    if upload is None:
        raise not_found("Upload")
    return upload


__all__: List[str] = ["router", "load_upload", "parse_pay_period", "safe_filename", "needs_recovery"]
