"""The signed-in user's id, roles and allowed review actions (PRO-40; FR-024, FR-042).

The browser never reads `user_roles` itself, so the UI asks here which review buttons
to show. Any signed-in user may call it, even with no role, so the UI can say why
nothing is available. The backend still checks every action on its own.
"""

from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.deps import CurrentUser, current_user
from app.services import review

router = APIRouter(tags=["me"])


class MeOut(BaseModel):
    id: str
    roles: List[str]
    review_actions: Dict[str, List[str]]


@router.get("/api/me", response_model=MeOut)
def me(user: CurrentUser = Depends(current_user)) -> MeOut:
    return MeOut(id=user.id, roles=sorted(user.roles), review_actions=review.actions_for(user.roles))
