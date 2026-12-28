"""Bank list (PRO-31; FR-035, DATA-009). Reference data for validation and the UI, not a payout feature."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.common import CurrentUser, get_repository, read_access
from app.api.schemas import BankList, BankOut
from app.db.repository import Repository

router = APIRouter(tags=["banks"])


@router.get("/api/banks", response_model=BankList)
def list_banks(user: CurrentUser = Depends(read_access), repo: Repository = Depends(get_repository)):
    active = sorted((b for b in repo.list_banks() if b.active), key=lambda b: (b.name.casefold(), b.code))
    return BankList(items=[BankOut.of(b) for b in active])
