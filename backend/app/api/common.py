"""Shared API dependencies: repository, job runner and read access (PRO-31).

Tests swap the repository with `app.dependency_overrides[get_repository]`.
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, HTTPException

from app.config import get_settings
from app.db.repository import Repository
from app.deps import CurrentUser, require_role
from app.services.jobs import JobRunner

# Who may read uploads, results and reference data. [ASSUMPTION] all three roles,
# as proposed in docs/api_contract.md; per-endpoint grants are still open (Q-024).
READ_ROLES = ("auditor", "approver", "admin")
UPLOAD_ROLES = ("auditor",)  # FR-001

read_access = require_role(*READ_ROLES)
upload_access = require_role(*UPLOAD_ROLES)


@lru_cache
def _supabase_repository() -> Repository:
    from app.db.client import get_supabase
    from app.db.supabase_repository import SupabaseRepository

    return SupabaseRepository(get_supabase())


def get_repository() -> Repository:
    return _supabase_repository()


def get_job_runner(repo: Repository = Depends(get_repository)) -> JobRunner:
    return JobRunner.from_settings(repo, get_settings())


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found")


__all__ = [
    "CurrentUser",
    "READ_ROLES",
    "UPLOAD_ROLES",
    "get_job_runner",
    "get_repository",
    "not_found",
    "read_access",
    "upload_access",
]
