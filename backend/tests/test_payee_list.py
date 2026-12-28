"""Payee-list export (PRO-54; FR-026, NFR-003, FR-044, DEC-029, DEC-030).

APPROVED = VERIFIED or reviewer-CLEARED; everything else BLOCKED, with a reason.
Accounts are masked, formulas neutralised, the file streamed a page at a time,
and each export audited. Synthetic data only; the in-memory repository stands in
for Supabase, and review statuses are set directly until PRO-38 adds the endpoint.
"""

from __future__ import annotations

import csv
import io
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api import common
from app.db.repository import MAX_PAGE, EmployeeQuery, InMemoryRepository
from app.deps import current_user, limiter
from app.services.payee_list import APPROVED, BLOCKED, COLUMNS, Export, decide, safe_cell
from tests import test_api as api_t
from tests.privacy import assert_no_unmasked_accounts

CLASSES = ("VERIFIED", "REVIEW_REQUIRED", "HIGH_RISK", None)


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


def completed_upload(client, content=api_t.SAMPLE) -> str:
    r = api_t.post_upload(client, content)
    assert r.status_code == 202, r.json()
    return r.json()["id"]


def get_csv(client, upload_id, user="approver-1", **params):
    return client.get(f"/api/uploads/{upload_id}/payee-list.csv", headers=api_t.as_(user), params=params)


def rows_of(r) -> list[dict]:
    text = r.content.decode("utf-8")
    assert text.startswith("﻿"), "BOM so Excel reads names as UTF-8"
    return list(csv.DictReader(io.StringIO(text[1:])))


def set_review(repo, upload_id, row_number, status):
    """Stand-in for PRO-38's review endpoint."""
    stored = repo._state.employees[upload_id]
    i = next(i for i, e in enumerate(stored) if e.row.row_number == row_number)
    stored[i] = replace(stored[i], review_status=status)


def first_row(repo, upload_id, classification):
    return next(e for e in repo._state.employees[upload_id] if e.classification == classification).row.row_number


# --- Decision table -------------------------------------------------------------------------


@pytest.mark.parametrize("classification", CLASSES)
def test_review_decisions_win_over_detection(classification):
    assert decide(classification, "CLEARED")[0] == APPROVED
    assert decide(classification, "CONFIRMED_GHOST")[0] == BLOCKED
    assert decide(classification, "ESCALATED")[0] == BLOCKED


@pytest.mark.parametrize(
    "classification, status",
    [("VERIFIED", APPROVED), ("REVIEW_REQUIRED", BLOCKED), ("HIGH_RISK", BLOCKED), (None, BLOCKED), ("ODD", BLOCKED)],
)
def test_open_records_follow_their_classification(classification, status):
    assert decide(classification, "OPEN")[0] == status


def test_unknown_review_status_fails_closed():
    assert decide("VERIFIED", "SOMETHING_NEW") == (BLOCKED, "Unknown review status")


def test_every_reason_is_fixed_text_without_data():
    reasons = {decide(c, s)[1] for c in CLASSES for s in ("OPEN", "CLEARED", "CONFIRMED_GHOST", "ESCALATED", "X")}
    assert all(r and not any(ch.isdigit() for ch in r) for r in reasons)


@pytest.mark.parametrize("value", ["=1+1", "+cmd", "-2", "@SUM(A1)", "\tx", "\rx"])
def test_formula_cells_are_neutralised(value):
    assert safe_cell(value) == "'" + value


@pytest.mark.parametrize("value", ["Works", "******1234", "", 12, 0.5, None])
def test_other_cells_are_unchanged(value):
    assert safe_cell(value) == value


# --- CSV endpoint ---------------------------------------------------------------------------


def test_csv_lists_every_record_with_status_reason_and_masked_account(client, repo):
    upload_id = completed_upload(client)
    r = get_csv(client, upload_id)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["cache-control"] == "no-store"
    disposition = r.headers["content-disposition"]
    assert disposition == f'attachment; filename="payee-list-2026-11-{upload_id[:8]}.csv"'

    rows = rows_of(r)
    assert len(rows) == 100
    assert tuple(rows[0]) == COLUMNS
    assert [int(x["row_number"]) for x in rows] == list(range(1, 101))
    for x in rows:
        assert x["bank_account"].startswith("******") and len(x["bank_account"]) == 10
        expected = APPROVED if x["classification"] == "VERIFIED" else BLOCKED
        assert x["payee_status"] == expected and x["reason"]
    assert {x["payee_status"] for x in rows} == {APPROVED, BLOCKED}  # the sample has both
    assert_no_unmasked_accounts(r.content.decode("utf-8"))


def test_reviews_change_the_list(client, repo):
    upload_id = completed_upload(client)
    high = first_row(repo, upload_id, "HIGH_RISK")
    verified = first_row(repo, upload_id, "VERIFIED")
    set_review(repo, upload_id, high, "CLEARED")
    set_review(repo, upload_id, verified, "CONFIRMED_GHOST")

    by_row = {int(x["row_number"]): x for x in rows_of(get_csv(client, upload_id))}
    assert (by_row[high]["payee_status"], by_row[high]["reason"]) == (APPROVED, "Cleared by a reviewer")
    assert by_row[verified]["payee_status"] == BLOCKED
    assert by_row[verified]["reason"] == "Confirmed ghost worker by a reviewer"


def test_filters_match_the_employee_list(client, repo):
    upload_id = completed_upload(client)
    listed = client.get(
        f"/api/uploads/{upload_id}/employees",
        headers=api_t.as_("auditor-1"),
        params={"classification": "HIGH_RISK", "limit": 500},
    ).json()
    rows = rows_of(get_csv(client, upload_id, classification="HIGH_RISK"))
    assert [x["employee_ref"] for x in rows] == [e["employee_ref"] for e in listed["items"]]
    assert rows and all(x["payee_status"] == BLOCKED for x in rows)

    flagged = rows_of(get_csv(client, upload_id, flagged="true"))
    assert all(x["classification"] != "VERIFIED" for x in flagged)
    assert rows_of(get_csv(client, upload_id, rule="NO_SUCH_RULE")) == []


def test_spreadsheet_formulas_in_the_file_stay_text(client, repo):
    content = api_t.csv_with(
        [
            'E-1,=HYPERLINK("http://x"),+Works,250000,9900000001,Access',
            "E-2,@Test Two,-Ops,250000,9900000002,Access",
        ]
    )
    rows = rows_of(get_csv(client, completed_upload(client, content)))
    assert [x["name"] for x in rows] == ['\'=HYPERLINK("http://x")', "'@Test Two"]
    assert [x["department"] for x in rows] == ["'+Works", "'-Ops"]


def test_each_export_is_audited_without_personal_data(client, repo):
    upload_id = completed_upload(client)
    get_csv(client, upload_id, user="auditor-1", classification="HIGH_RISK", flagged="true")
    entry = repo.audit_log[-1]
    assert (entry.action, entry.target_type, entry.target_id, entry.actor_id) == (
        "payee_list.exported",
        "upload",
        upload_id,
        "auditor-1",
    )
    high_risk = sum(1 for e in repo._state.employees[upload_id] if e.classification == "HIGH_RISK")
    assert entry.after == {"filters": {"classification": "HIGH_RISK", "flagged": True}, "rows": high_risk}
    assert_no_unmasked_accounts(entry.after, api_t.SAMPLE_NAMES)


def test_not_ready_unknown_and_access(client, repo):
    from datetime import date

    queued = repo.create_upload("q.csv", date(2026, 11, 1), [], [])
    assert api_t.assert_error(get_csv(client, queued.id), 409)["detail"] == (
        "Payee list is not available: upload is queued"
    )
    api_t.assert_error(get_csv(client, "00000000-0000-4000-8000-000000000000"), 404)
    api_t.assert_error(get_csv(client, "not-a-uuid"), 422)

    upload_id = completed_upload(client)
    api_t.assert_error(get_csv(client, upload_id, user=None), 401)
    api_t.assert_error(get_csv(client, upload_id, user="nobody-1"), 403)
    api_t.assert_error(get_csv(client, upload_id, review_status="MAYBE"), 422)
    for user in ("auditor-1", "approver-1", "admin-1"):
        assert get_csv(client, upload_id, user=user).status_code == 200
    assert not any(e.action == "payee_list.exported" and e.actor_id == "nobody-1" for e in repo.audit_log)


def test_cors_exposes_the_download_filename(client):
    origin = main.settings.allowed_origins[0] if hasattr(main, "settings") else None
    if not origin:
        pytest.skip("no allowed origin configured in tests")
    upload_id = completed_upload(client)
    r = client.get(f"/api/uploads/{upload_id}/payee-list.csv", headers={**api_t.as_("auditor-1"), "Origin": origin})
    assert "content-disposition" in r.headers.get("access-control-expose-headers", "").lower()


# --- Summary endpoint -----------------------------------------------------------------------


def test_summary_counts_match_the_csv(client, repo):
    upload_id = completed_upload(client)
    set_review(repo, upload_id, first_row(repo, upload_id, "HIGH_RISK"), "CLEARED")
    rows = rows_of(get_csv(client, upload_id))
    r = client.get(f"/api/uploads/{upload_id}/payee-list", headers=api_t.as_("approver-1"))
    assert r.status_code == 200, r.json()
    body = r.json()
    assert body["upload_id"] == upload_id and body["total"] == len(rows) == 100
    assert body["approved"] == sum(x["payee_status"] == APPROVED for x in rows)
    assert body["blocked"] == sum(x["payee_status"] == BLOCKED for x in rows)
    assert sum(x["count"] for x in body["reasons"]) == 100
    assert {"payee_status": APPROVED, "reason": "Cleared by a reviewer", "count": 1} in body["reasons"]
    assert [x["payee_status"] for x in body["reasons"]] == sorted(x["payee_status"] for x in body["reasons"])


def test_summary_is_not_ready_before_analysis(client, repo):
    from datetime import date

    queued = repo.create_upload("q.csv", date(2026, 11, 1), [], [])
    api_t.assert_error(client.get(f"/api/uploads/{queued.id}/payee-list", headers=api_t.as_("admin-1")), 409)


# --- Streaming ------------------------------------------------------------------------------


class CountingRepo:
    def __init__(self, inner) -> None:
        self.inner = inner
        self.calls: list[EmployeeQuery] = []

    def list_employees(self, upload_id, query):
        self.calls.append(query)
        return self.inner.list_employees(upload_id, query)


def test_large_upload_is_read_and_sent_a_page_at_a_time(client, repo):
    n = 2 * MAX_PAGE + 3
    content = api_t.csv_with([f"E-{i},Test {i},Works,250000,{9900000000 + i},Access" for i in range(1, n + 1)])
    upload_id = completed_upload(client, content)

    counting = CountingRepo(repo)
    export = Export(counting, upload_id, EmployeeQuery(limit=1))
    chunks = list(export.csv_chunks())
    assert [q.limit for q in counting.calls] == [MAX_PAGE] * 3
    assert [q.offset for q in counting.calls] == [0, MAX_PAGE, 2 * MAX_PAGE]
    assert all(q.sort_by == "row_number" and q.sort_order == "asc" for q in counting.calls)
    assert len(chunks) == 1 + 3  # header, then one chunk per page
    assert sum(c.count("\r\n") for c in chunks) == n + 1
    assert export.total() == n
