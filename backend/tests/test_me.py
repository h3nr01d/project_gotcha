"""GET /api/me: the signed-in user's roles and allowed review actions (PRO-40; FR-024, FR-042).

The review screen shows only the buttons listed here; the review endpoint still checks
every change, so these tests also tie the list to `review.check`.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app.deps import current_user
from app.services import review
from tests import test_api as api_t


@pytest.fixture
def client():
    main.app.dependency_overrides[current_user] = api_t.fake_user
    yield TestClient(main.app, raise_server_exceptions=False)
    main.app.dependency_overrides.clear()


def get_me(client, user):
    return client.get("/api/me", headers=api_t.as_(user))


def test_auditor(client):
    r = get_me(client, "auditor-1")
    assert r.status_code == 200
    assert r.json() == {
        "id": "auditor-1",
        "roles": ["auditor"],
        "review_actions": {"OPEN": ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"]},
    }


def test_approver(client):
    body = get_me(client, "approver-1").json()
    assert body["roles"] == ["approver"]
    assert body["review_actions"] == {
        "CLEARED": ["OPEN"],
        "CONFIRMED_GHOST": ["OPEN"],
        "ESCALATED": ["CLEARED", "CONFIRMED_GHOST", "OPEN"],
        "OPEN": ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"],
    }


@pytest.mark.parametrize("user", ["admin-1", "nobody-1"])
def test_no_review_actions_without_a_reviewer_role(client, user):
    body = get_me(client, user).json()
    assert body["id"] == user
    assert body["review_actions"] == {}


def test_signed_out_is_401_with_envelope(client):
    r = get_me(client, None)
    assert r.status_code == 401
    assert set(r.json()) >= {"detail", "status_code", "error_id"}


@pytest.mark.parametrize(
    "roles", [frozenset(), frozenset({"auditor"}), frozenset({"approver"}), frozenset({"auditor", "approver", "admin"})]
)
def test_actions_match_the_endpoint_rules(roles):
    """Every listed action passes `check`, and every action `check` allows is listed."""
    actions = review.actions_for(roles)
    for current in review.STATUSES:
        for target in review.STATUSES:
            listed = target in actions.get(current, [])
            assert listed == (review.check(current, target, roles) is None), (current, target, sorted(roles))
