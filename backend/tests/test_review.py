"""Review endpoint and history (PRO-38; FR-024, FR-044, DEC-027, NFR-003).

Who may move a case where (Q-026 assumption), the mandatory note, masking, stale-screen
and race protection, the audit row per decision, history read back from the audit log,
and the effect on the payee list (PRO-54). Synthetic data only.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api import common
from app.db.repository import InMemoryRepository
from app.deps import current_user, limiter
from app.services import review
from tests import test_api as api_t
from tests.privacy import assert_no_unmasked_accounts

ALL_ROLES = ("auditor", "approver", "admin")


@pytest.fixture
def repo():
    return InMemoryRepository(clock=api_t.Clock(), banks=api_t.BANKS)


@pytest.fixture
def client(repo):
    main.app.dependency_overrides[common.get_repository] = lambda: repo
    main.app.dependency_overrides[current_user] = api_t.fake_user
    limiter.reset()
    yield TestClient(main.app, raise_server_exceptions=False)
    main.app.dependency_overrides.clear()
    limiter.reset()


@pytest.fixture
def case(client, repo):
    """A HIGH_RISK employee of an analysed sample upload: (upload_id, employee_id)."""
    r = api_t.post_upload(client)
    assert r.status_code == 202, r.json()
    upload_id = r.json()["id"]
    e = next(e for e in repo._state.employees[upload_id] if e.classification == "HIGH_RISK")
    return upload_id, e.id


# A valid reason code per decision (PRO-53); a reopen to OPEN takes none.
DEFAULT_REASON = {
    "CLEARED": "VERIFIED_IN_PERSON",
    "CONFIRMED_GHOST": "PERSON_DOES_NOT_EXIST",
    "ESCALATED": "NEEDS_HR_CONFIRMATION",
}
_DEFAULT = object()


def patch(
    client, employee_id, status, expected="OPEN", note="Checked against HR file", user="auditor-1", reason=_DEFAULT
):
    body = {"status": status, "expected_status": expected, "note": note}
    reason = DEFAULT_REASON.get(status) if reason is _DEFAULT else reason
    if reason is not None:
        body["reason_code"] = reason
    return client.patch(f"/api/employees/{employee_id}/review", headers=api_t.as_(user), json=body)


def reviews(repo):
    return [a for a in repo.audit_log if a.action == "employee.reviewed"]


# --- Rules ------------------------------------------------------------------------------------


EXPECTED = {
    ("OPEN", "CLEARED"): {"auditor", "approver"},
    ("OPEN", "CONFIRMED_GHOST"): {"auditor", "approver"},
    ("OPEN", "ESCALATED"): {"auditor", "approver"},
    ("ESCALATED", "CLEARED"): {"approver"},
    ("ESCALATED", "CONFIRMED_GHOST"): {"approver"},
    ("CLEARED", "OPEN"): {"approver"},
    ("CONFIRMED_GHOST", "OPEN"): {"approver"},
    ("ESCALATED", "OPEN"): {"approver"},
}


@pytest.mark.parametrize("current", review.STATUSES)
@pytest.mark.parametrize("target", review.STATUSES)
@pytest.mark.parametrize("role", ALL_ROLES)
def test_transition_matrix(current, target, role):
    refusal = review.check(current, target, frozenset({role}))
    if role in EXPECTED.get((current, target), set()):
        assert refusal is None
    elif current == target or (current, target) not in EXPECTED:
        assert refusal is not None and refusal.status_code == 409
    else:
        assert refusal is not None and refusal.status_code == 403


def test_admin_alone_cannot_review():
    assert "admin" not in review.REVIEW_ROLES


@pytest.mark.parametrize("note", ["", "   ", "\n\t"])
def test_note_is_required(note):
    with pytest.raises(ValueError, match="required"):
        review.clean_note(note)


def test_note_is_trimmed_capped_and_masked():
    assert review.clean_note("  paid into 9900000001 twice  ") == "paid into ******0001 twice"
    review.clean_note("x" * review.NOTE_MAX)
    with pytest.raises(ValueError, match="longer"):
        review.clean_note("x" * (review.NOTE_MAX + 1))


# --- PATCH ------------------------------------------------------------------------------------


def test_review_is_saved_audited_and_returned(client, repo, case):
    _, employee_id = case
    r = patch(client, employee_id, "CLEARED", note="  Verified in person  ")
    assert r.status_code == 200, r.json()
    body = r.json()
    assert (body["review_status"], body["review_note"], body["reviewed_by"]) == (
        "CLEARED",
        "Verified in person",
        "auditor-1",
    )
    assert body["reviewed_at"]

    again = client.get(f"/api/employees/{employee_id}", headers=api_t.as_("admin-1")).json()
    assert (again["review_status"], again["review_note"]) == ("CLEARED", "Verified in person")

    [entry] = reviews(repo)
    assert (entry.target_type, entry.target_id, entry.actor_id) == ("employee", employee_id, "auditor-1")
    assert entry.before == {"review_status": "OPEN", "review_reason": None, "review_note": None}
    assert entry.after["review_status"] == "CLEARED" and entry.after["review_note"] == "Verified in person"
    assert entry.after["review_reason"] == "VERIFIED_IN_PERSON" == body["review_reason"]


def test_account_numbers_in_notes_are_masked_everywhere(client, repo, case):
    _, employee_id = case
    r = patch(client, employee_id, "CONFIRMED_GHOST", note="Salary goes to 9900000001, same as E-7")
    assert r.json()["review_note"] == "Salary goes to ******0001, same as E-7"
    history = client.get(f"/api/employees/{employee_id}/reviews", headers=api_t.as_("auditor-1")).json()
    for value in (r.json(), history, [a.after for a in reviews(repo)], repo.get_employee(employee_id).review_note):
        assert_no_unmasked_accounts(value)


def test_missing_note_is_422_and_changes_nothing(client, repo, case):
    _, employee_id = case
    body = api_t.assert_error(patch(client, employee_id, "CLEARED", note="   "), 422)
    assert body["detail"][0]["loc"] == ["body", "note"]
    assert repo.get_employee(employee_id).review_status == "OPEN" and reviews(repo) == []


def test_stale_screen_is_409_and_changes_nothing(client, repo, case):
    _, employee_id = case
    assert patch(client, employee_id, "ESCALATED").status_code == 200
    body = api_t.assert_error(patch(client, employee_id, "CLEARED", expected="OPEN", user="approver-1"), 409)
    assert "changed by someone else" in body["detail"]
    assert repo.get_employee(employee_id).review_status == "ESCALATED" and len(reviews(repo)) == 1


def test_a_change_between_read_and_write_is_409(client, repo, case, monkeypatch):
    _, employee_id = case
    real = repo.review_employee

    def racing(employee_id_, expected, *args):
        real(employee_id_, expected, "ESCALATED", "NEEDS_HR_CONFIRMATION", "other reviewer", "approver-1", *args[-2:])
        return real(employee_id_, expected, *args)

    monkeypatch.setattr(repo, "review_employee", racing)
    api_t.assert_error(patch(client, employee_id, "CLEARED"), 409)
    assert repo.get_employee(employee_id).review_status == "ESCALATED"
    assert len(reviews(repo)) == 1  # only the winner's audit row


def test_escalation_goes_to_an_approver(client, repo, case):
    _, employee_id = case
    assert patch(client, employee_id, "ESCALATED", user="auditor-1").status_code == 200
    body = api_t.assert_error(patch(client, employee_id, "CLEARED", expected="ESCALATED", user="auditor-1"), 403)
    assert body["detail"] == "Only an approver can change a case from ESCALATED to CLEARED"

    # the approver's queue is the escalated filter (DEC-027: in-app status only)
    upload_id = repo.get_employee(employee_id).upload_id
    queue = client.get(
        f"/api/uploads/{upload_id}/employees", headers=api_t.as_("approver-1"), params={"review_status": "ESCALATED"}
    ).json()
    assert [e["id"] for e in queue["items"]] == [employee_id]

    r = patch(client, employee_id, "CONFIRMED_GHOST", expected="ESCALATED", user="approver-1")
    assert r.status_code == 200 and r.json()["reviewed_by"] == "approver-1"


def test_decided_cases_must_be_reopened_first(client, repo, case):
    _, employee_id = case
    assert patch(client, employee_id, "CLEARED").status_code == 200
    body = api_t.assert_error(patch(client, employee_id, "CONFIRMED_GHOST", expected="CLEARED"), 409)
    assert "reopen it first" in body["detail"]
    api_t.assert_error(patch(client, employee_id, "OPEN", expected="CLEARED", user="auditor-1"), 403)
    assert patch(client, employee_id, "OPEN", expected="CLEARED", user="approver-1").status_code == 200
    assert patch(client, employee_id, "CONFIRMED_GHOST", user="auditor-1").status_code == 200
    api_t.assert_error(
        patch(client, employee_id, "CONFIRMED_GHOST", expected="CONFIRMED_GHOST", user="approver-1"), 409
    )


@pytest.mark.parametrize("user, status", [(None, 401), ("nobody-1", 403), ("admin-1", 403)])
def test_who_cannot_review(client, repo, case, user, status):
    _, employee_id = case
    api_t.assert_error(patch(client, employee_id, "CLEARED", user=user), status)
    assert reviews(repo) == []


def test_bad_requests(client, case):
    _, employee_id = case
    api_t.assert_error(patch(client, "00000000-0000-4000-8000-000000000000", "CLEARED"), 404)
    api_t.assert_error(patch(client, "not-a-uuid", "CLEARED"), 422)
    api_t.assert_error(patch(client, employee_id, "MAYBE"), 422)
    api_t.assert_error(patch(client, employee_id, "CLEARED", note="x" * (review.NOTE_MAX + 1)), 422)
    r = client.patch(f"/api/employees/{employee_id}/review", headers=api_t.as_("auditor-1"), json={"status": "CLEARED"})
    api_t.assert_error(r, 422)


# --- History and the payee list ---------------------------------------------------------------


def test_history_lists_every_decision_oldest_first(client, repo, case):
    _, employee_id = case
    patch(client, employee_id, "ESCALATED", note="Needs HR check")
    patch(client, employee_id, "CLEARED", expected="ESCALATED", note="HR confirmed", user="approver-1")
    patch(client, employee_id, "OPEN", expected="CLEARED", note="New evidence", user="approver-1")

    r = client.get(f"/api/employees/{employee_id}/reviews", headers=api_t.as_("admin-1"))
    assert r.status_code == 200, r.json()
    steps = [(i["from_status"], i["to_status"], i["note"], i["reviewed_by"]) for i in r.json()["items"]]
    assert steps == [
        ("OPEN", "ESCALATED", "Needs HR check", "auditor-1"),
        ("ESCALATED", "CLEARED", "HR confirmed", "approver-1"),
        ("CLEARED", "OPEN", "New evidence", "approver-1"),
    ]
    assert all(i["reviewed_at"] for i in r.json()["items"])


def test_history_access(client, case):
    _, employee_id = case
    url = f"/api/employees/{employee_id}/reviews"
    assert client.get(url, headers=api_t.as_("auditor-1")).json() == {"items": []}
    api_t.assert_error(client.get(url, headers=api_t.as_("nobody-1")), 403)
    api_t.assert_error(
        client.get("/api/employees/00000000-0000-4000-8000-000000000000/reviews", headers=api_t.as_("auditor-1")), 404
    )


def test_clearing_a_case_approves_it_on_the_payee_list(client, repo, case):
    upload_id, employee_id = case
    row = repo.get_employee(employee_id).row.row_number
    payee = client.get(f"/api/uploads/{upload_id}/payee-list", headers=api_t.as_("approver-1")).json()
    assert patch(client, employee_id, "CLEARED").status_code == 200
    after = client.get(f"/api/uploads/{upload_id}/payee-list", headers=api_t.as_("approver-1")).json()
    assert after["approved"] == payee["approved"] + 1
    csv_text = client.get(f"/api/uploads/{upload_id}/payee-list.csv", headers=api_t.as_("approver-1")).text
    line = next(x for x in csv_text.splitlines() if x.startswith(f"{row},"))
    assert ",APPROVED,Cleared by a reviewer," in line


# --- Reason codes (PRO-53) --------------------------------------------------------------------


def test_every_decision_has_reason_codes_and_a_reopen_has_none():
    assert set(review.REASON_CODES) == {"CLEARED", "CONFIRMED_GHOST", "ESCALATED"}
    codes = [code for codes in review.REASON_CODES.values() for code, _ in codes]
    assert len(codes) == len(set(codes)) == len(review.ALL_REASON_CODES)
    for code in codes:
        assert code.isupper() and code.replace("_", "").isalpha()  # no personal data, safe to report


@pytest.mark.parametrize("target", ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"])
def test_check_reason(target):
    for code, _ in review.REASON_CODES[target]:
        assert review.check_reason(target, code) is None
    assert "required" in review.check_reason(target, None)
    other = next(t for t in review.REASON_CODES if t != target)
    assert "is not a reason code" in review.check_reason(target, review.REASON_CODES[other][0][0])
    assert "is not a reason code" in review.check_reason(target, "MADE_UP")
    assert review.check_reason("OPEN", None) is None
    assert "takes no reason code" in review.check_reason("OPEN", "VERIFIED_IN_PERSON")


@pytest.mark.parametrize(
    "status, reason",
    [("CLEARED", None), ("CLEARED", "PERSON_DOES_NOT_EXIST"), ("CONFIRMED_GHOST", "MADE_UP"), ("ESCALATED", "")],
)
def test_missing_or_mismatched_reason_is_422_and_changes_nothing(client, repo, case, status, reason):
    _, employee_id = case
    r = patch(client, employee_id, status, reason=reason)
    body = api_t.assert_error(r, 422)
    assert body["detail"][0]["loc"] == ["body", "reason_code"]
    assert repo.get_employee(employee_id).review_status == "OPEN"
    assert reviews(repo) == []


def test_reopen_takes_no_reason_and_clears_it(client, repo, case):
    _, employee_id = case
    assert patch(client, employee_id, "CLEARED").status_code == 200
    r = patch(client, employee_id, "OPEN", expected="CLEARED", user="approver-1", reason="VERIFIED_IN_PERSON")
    api_t.assert_error(r, 422)
    r = patch(client, employee_id, "OPEN", expected="CLEARED", user="approver-1")
    assert r.status_code == 200 and r.json()["review_reason"] is None
    assert reviews(repo)[-1].before["review_reason"] == "VERIFIED_IN_PERSON"


def test_history_shows_each_reason(client, case):
    _, employee_id = case
    patch(client, employee_id, "ESCALATED")
    patch(client, employee_id, "CONFIRMED_GHOST", expected="ESCALATED", user="approver-1", reason="LEFT_STILL_PAID")
    items = client.get(f"/api/employees/{employee_id}/reviews", headers=api_t.as_("auditor-1")).json()["items"]
    assert [i["reason_code"] for i in items] == ["NEEDS_HR_CONFIRMATION", "LEFT_STILL_PAID"]


def test_reason_code_list_endpoint(client):
    r = client.get("/api/review/reason-codes", headers=api_t.as_("auditor-1"))
    assert r.status_code == 200, r.json()
    statuses = r.json()["statuses"]
    assert {s: [c["code"] for c in cs] for s, cs in statuses.items()} == {
        s: [c for c, _ in cs] for s, cs in review.REASON_CODES.items()
    }
    assert all(c["label"] for cs in statuses.values() for c in cs)
    api_t.assert_error(client.get("/api/review/reason-codes", headers=api_t.as_("nobody-1")), 403)


def test_migration_constraint_lists_the_same_codes():
    from pathlib import Path

    sql = (Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "0005_review_reason_codes.sql").read_text()
    for code in review.ALL_REASON_CODES:
        assert f"'{code}'" in sql
