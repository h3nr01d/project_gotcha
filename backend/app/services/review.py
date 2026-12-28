"""Who may change a case's review status, and to what (PRO-38; FR-024, DEC-027).

Q-026 (answered 2026-12-25): the roles below are confirmed as built. They follow FR-024 and DEC-027
(escalated cases go to an approver) and keep `admin` to user administration:

| From | To | Who |
|---|---|---|
| OPEN | CLEARED, CONFIRMED_GHOST, ESCALATED | auditor, approver |
| ESCALATED | CLEARED, CONFIRMED_GHOST | approver |
| CLEARED, CONFIRMED_GHOST, ESCALATED | OPEN (reopen) | approver |

Any other change (for example CLEARED straight to CONFIRMED_GHOST) must reopen first.
Every decision also needs a reason code from a fixed list for its status (PRO-53); a
reopen (back to OPEN) takes none. [ASSUMPTION] the list is Proposed (DEC-034) until
both founders agree it. Every change needs a note (FR-024). Notes are free text, so account numbers in them are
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

# Reason codes per decision (PRO-53, DEC-034 Proposed). Codes hold no personal data, so
# they are safe to count and report (FR-061). Keep this list and migration 0005's check
# constraint in step.
REASON_CODES: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "CONFIRMED_GHOST": (
        ("PERSON_DOES_NOT_EXIST", "Person does not exist"),
        ("LEFT_STILL_PAID", "Left or retired but still paid"),
        ("DECEASED_STILL_PAID", "Deceased but still paid"),
        ("DUPLICATE_EMPLOYEE", "Duplicate of another employee"),
        ("PAID_TO_OTHERS_ACCOUNT", "Salary paid into someone else's account"),
    ),
    "CLEARED": (
        ("VERIFIED_IN_PERSON", "Verified in person"),
        ("CONFIRMED_BY_HR", "Confirmed by HR records"),
        ("LEGITIMATE_SHARED_ACCOUNT", "Legitimate shared account"),
        ("DATA_ERROR_CORRECTED", "Data entry error, corrected"),
        ("KNOWN_EXCEPTION", "Known exception (for example approved leave)"),
    ),
    "ESCALATED": (
        ("NEEDS_HR_CONFIRMATION", "Needs HR confirmation"),
        ("NEEDS_PHYSICAL_VERIFICATION", "Needs physical verification"),
        ("POSSIBLE_INSIDER_INVOLVEMENT", "Possible insider involvement"),
    ),
}
ALL_REASON_CODES = frozenset(code for codes in REASON_CODES.values() for code, _ in codes)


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


def check_reason(target: str, reason_code: Optional[str]) -> Optional[str]:
    """None when `reason_code` fits `target`; otherwise the 422 message (PRO-53)."""
    allowed = [code for code, _ in REASON_CODES.get(target, ())]
    if not allowed:
        return None if reason_code is None else f"A change to {target} takes no reason code"
    if reason_code is None:
        return f"A reason code is required for {target}"
    if reason_code not in allowed:
        return f"That is not a reason code for {target}"  # never echo the value (NFR-004)
    return None


def clean_note(note: str) -> str:
    """Trimmed, account numbers masked. Raises ValueError if empty or too long (FR-024)."""
    text = (note or "").strip()
    if not text:
        raise ValueError("a note is required")
    if len(text) > NOTE_MAX:
        raise ValueError(f"the note is longer than {NOTE_MAX} characters")
    return mask_accounts_in_text(text)
