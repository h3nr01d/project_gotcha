"""Audit writer: one append-only `audit_log` row per audited action (FR-044, DEC-012).

`audit_log` is never deleted, so what goes in must be minimal and masked:
`before`/`after` hold the changed fields only, and every string passes through
`mask_accounts_in_text`, so a stray account number is stored as `******1234`.
Callers should not put names or other personal data in them at all.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from app.db.repository import AuditEntry, Repository
from app.domain.masking import mask_accounts_in_text

logger = logging.getLogger("gotcha.audit")

# FR-044. New actions are added here first, so a typo cannot create a new action name.
ACTIONS = frozenset(
    {
        "upload.created",
        "employee.reviewed",
        "payee_list.exported",
        "payout.previewed",
        "payout.executed",
        "payout.status_changed",
        "role.granted",
        "role.revoked",
    }
)


def _masked(value: Any) -> Any:
    if isinstance(value, str):
        return mask_accounts_in_text(value)
    if isinstance(value, dict):
        return {str(k): _masked(v) for k, v in value.items()}
    if isinstance(value, list) or isinstance(value, tuple):
        return [_masked(v) for v in value]
    return value


def build(
    *,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    before: Optional[Dict[str, Any]] = None,
    after: Optional[Dict[str, Any]] = None,
) -> AuditEntry:
    """A checked, masked audit entry, for a store that writes it in the same transaction as the change."""
    if action not in ACTIONS:
        raise ValueError(f"unknown audit action {action!r}")
    return AuditEntry(
        action=action,
        target_type=target_type,
        target_id=target_id,
        actor_id=actor_id,
        before=_masked(before) if before is not None else None,
        after=_masked(after) if after is not None else None,
    )


def record(
    repo: Repository,
    *,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    before: Optional[Dict[str, Any]] = None,
    after: Optional[Dict[str, Any]] = None,
) -> AuditEntry:
    """Write one audit row. Raises if the write fails: an audited action must not pass silently."""
    entry = build(
        action=action, target_type=target_type, target_id=target_id, actor_id=actor_id, before=before, after=after
    )
    repo.append_audit(entry)
    logger.info("audit %s %s %s", action, target_type, target_id or "-")
    return entry
