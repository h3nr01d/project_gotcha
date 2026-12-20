"""Who may change a case's review status, and to what (PRO-38; FR-024, DEC-027).

[ASSUMPTION] Q-026: the roles below are not confirmed. They follow FR-024 and DEC-027
(escalated cases go to an approver) and keep `admin` to user administration:

| From | To | Who |
|---|---|---|
| OPEN | CLEARED, CONFIRMED_GHOST, ESCALATED | auditor, approver |
| ESCALATED | CLEARED, CONFIRMED_GHOST | approver |
| CLEARED, CONFIRMED_GHOST, ESCALATED | OPEN (reopen) | approver |

Any other change (for example CLEARED straight to CONFIRMED_GHOST) must reopen first.
Every change needs a note (FR-024). Notes are free text, so account numbers in them are
masked before they are stored (NFR-003).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

from app.domain.masking import mask_accounts_in_text

STATUSES = ("OPEN", "CLEARED", "CONFIRMED_GHOST", "ESCALATED")
NOTE_MAX = 2000

_REVIEWERS = frozenset({"auditor", "approver"})
_APPROVERS = frozenset({"approver"})

TRANSITIONS: Dict[Tuple[str, str], FrozenSet[str]] = {
    ("OPEN", "CLEARED"): _REVIEWERS,
    ("OPEN", "CONFIRMED_GHOST"): _REVIEWERS,
    ("OPEN", "ESCALATED"): _REVIEWERS,
    ("ESCALATED", "CLEARED"): _APPROVERS,
    ("ESCALATED", "CONFIRMED_GHOST"): _APPROVERS,
    ("CLEARED", "OPEN"): _APPROVERS,
    ("CONFIRMED_GHOST", "OPEN"): _APPROVERS,
    ("ESCALATED", "OPEN"): _APPROVERS,
}

REVIEW_ROLES = frozenset().union(*TRANSITIONS.values())


@dataclass(frozen=True)
class Refusal:
    status_code: int  # 403 wrong role, 409 change not allowed from this status
    detail: str


def check(current: str, target: str, roles: FrozenSet[str]) -> Optional[Refusal]:
    """None when `roles` may move a case from `current` to `target`."""
    if current == target:
        return Refusal(409, f"The case is already {target}")
    allowed = TRANSITIONS.get((current, target))
    if allowed is None:
        return Refusal(409, f"A {current} case cannot change to {target}; reopen it first")
    if not roles & allowed:
        who = " or ".join(sorted(allowed))
        return Refusal(403, f"Only an {who} can change a case from {current} to {target}")
    return None


def actions_for(roles: FrozenSet[str]) -> Dict[str, List[str]]:
    """For each current status, the statuses these roles may move a case to (PRO-40).

    The UI shows only these buttons; `check` still decides on every request.
    """
    actions: Dict[str, List[str]] = {}
    for (current, target), allowed in TRANSITIONS.items():
        if roles & allowed:
            actions.setdefault(current, []).append(target)
    return {current: sorted(targets) for current, targets in sorted(actions.items())}


def clean_note(note: str) -> str:
    """Trimmed, account numbers masked. Raises ValueError if empty or too long (FR-024)."""
    text = (note or "").strip()
    if not text:
        raise ValueError("a note is required")
    if len(text) > NOTE_MAX:
        raise ValueError(f"the note is longer than {NOTE_MAX} characters")
    return mask_accounts_in_text(text)
