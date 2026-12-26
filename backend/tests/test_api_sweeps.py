"""Cross-cutting API checks over every route (PRO-32; NFR-001, NFR-003, NFR-004, NFR-005, FR-044).

Each sweep builds its list of routes from `app.routes`, so a new endpoint fails these
tests until it is added to the tables below, with its roles, its privacy rules and
its audit action:

1. Role matrix: signed out is 401, no role is 403, and each role gets what
   docs/api_contract.md says. Every /api route depends on the signed-in user.
2. Privacy sweep: every GET route, and error responses (404, 409, 422), carry no
   unmasked account number, and no name outside the three routes meant to show
   names. Logs written during the sweep carry neither.
3. Audit sweep: every write, plus the payee-list CSV, writes exactly one masked
   audit row; reads and refused writes write none.
4. Malformed uploads through the API: empty, not UTF-8, binary, header only.

Synthetic data only (`sample_data/payroll_100.csv`).
"""

from __future__ import annotations

import logging
import re
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import main
from app.api import common
from app.db.repository import MAX_PAGE, InMemoryRepository
from app.deps import current_user, limiter
from tests import test_api as api_t
from tests.privacy import assert_no_unmasked_accounts, find_unmasked_accounts

MISSING = "00000000-0000-4000-8000-000000000000"
ACCOUNT_LIKE = "9900001234"  # ten digits: what an account number looks like in a request
NOTE = f"Salary paid into {ACCOUNT_LIKE}, checked with HR"  # stored masked

SIGNED_OUT = None
NO_ROLE = "nobody-1"
AUDITOR, APPROVER, ADMIN = "auditor-1", "approver-1", "admin-1"
READERS = frozenset({AUDITOR, APPROVER, ADMIN})
USERS = (SIGNED_OUT, NO_ROLE, AUDITOR, APPROVER, ADMIN)

Route = Tuple[str, str]  # (method, path template)


def api_routes() -> Set[Route]:
    """Every /api route the app serves, except the public health check."""
    return {
        (method, r.path)
        for r in main.app.routes
        if isinstance(r, APIRoute) and r.path.startswith("/api") and r.path != "/api/health"
        for method in r.methods
    }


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
def ids(client, repo) -> Dict[str, str]:
    """An analysed sample upload and one of its HIGH_RISK employees."""
    r = api_t.post_upload(client)
    assert r.status_code == 202, r.json()
    upload_id = r.json()["id"]
    assert client.get(f"/api/uploads/{upload_id}", headers=api_t.as_(AUDITOR)).json()["status"] == "completed"
    employee = next(e for e in repo._state.employees[upload_id] if e.classification == "HIGH_RISK")
    return {"upload_id": upload_id, "employee_id": employee.id}


def review_body(**changes) -> dict:
    body = {"status": "CLEARED", "expected_status": "OPEN", "reason_code": "CONFIRMED_BY_HR", "note": NOTE}
    body.update(changes)
    return body


def call(client, method: str, path: str, user: Optional[str], ids: Dict[str, str], query: str = ""):
    url = path.format(**ids) + query
    headers = api_t.as_(user)
    if (method, path) == ("POST", "/api/uploads"):
        return api_t.post_upload(client, user=user)
    if method == "PATCH":
        return client.patch(url, headers=headers, json=review_body())
    return client.request(method, url, headers=headers)


# --- 1. Role matrix (NFR-001, NFR-005; docs/api_contract.md) ---------------------------------------

# Who may call each route, and the status they get. Add every new route here.
# [ASSUMPTION] Read grants follow Q-024 (open); review roles follow Q-026 (answered).
MATRIX: Dict[Route, Tuple[FrozenSet[str], int]] = {
    ("POST", "/api/uploads"): (frozenset({AUDITOR}), 202),
    ("GET", "/api/uploads"): (READERS, 200),
    ("GET", "/api/uploads/{upload_id}"): (READERS, 200),
    ("GET", "/api/uploads/{upload_id}/analysis"): (READERS, 200),
    ("GET", "/api/uploads/{upload_id}/network"): (READERS, 200),
    ("GET", "/api/uploads/{upload_id}/employees"): (READERS, 200),
    ("GET", "/api/uploads/{upload_id}/payee-list"): (READERS, 200),
    ("GET", "/api/uploads/{upload_id}/payee-list.csv"): (READERS, 200),
    ("GET", "/api/employees/{employee_id}"): (READERS, 200),
    ("GET", "/api/employees/{employee_id}/reviews"): (READERS, 200),
    ("PATCH", "/api/employees/{employee_id}/review"): (frozenset({AUDITOR, APPROVER}), 200),
    ("GET", "/api/review/reason-codes"): (READERS, 200),
    ("GET", "/api/banks"): (READERS, 200),
    ("GET", "/api/me"): (READERS | {NO_ROLE}, 200),  # any signed-in user, even with no role
}


def test_the_role_matrix_lists_every_route():
    assert set(MATRIX) == api_routes(), "add the new route to MATRIX (and to the sweeps below)"


def _dependencies(dependant):
    for sub in dependant.dependencies:
        yield sub.call
        yield from _dependencies(sub)


def test_every_api_route_needs_a_signed_in_user():
    routes = [r for r in main.app.routes if isinstance(r, APIRoute) and r.path.startswith("/api")]
    open_routes = {r.path for r in routes if current_user not in set(_dependencies(r.dependant))}
    assert open_routes == {"/api/health"}


@pytest.mark.parametrize("route", sorted(MATRIX), ids=lambda r: f"{r[0]} {r[1]}")
@pytest.mark.parametrize("user", USERS, ids=lambda u: u or "signed-out")
def test_role_matrix(client, repo, ids, route, user):
    method, path = route
    allowed, ok_status = MATRIX[route]
    audit_before, uploads_before = len(repo.audit_log), repo.list_uploads(10, 0)[1]
    r = call(client, method, path, user, ids)
    if user is SIGNED_OUT:
        api_t.assert_error(r, 401)
    elif user in allowed:
        assert r.status_code == ok_status, r.text[:300]
        return
    else:
        api_t.assert_error(r, 403)
    # a refused call changes nothing and writes no audit row
    assert (len(repo.audit_log), repo.list_uploads(10, 0)[1]) == (audit_before, uploads_before)
    assert repo.get_employee(ids["employee_id"]).review_status == "OPEN"


# --- 2. Privacy sweep (NFR-003, NFR-004) -----------------------------------------------------------

# The GET calls to sweep, per route, with the query strings worth trying. Add every new GET route.
GET_CALLS: Dict[str, List[str]] = {
    "/api/uploads": ["", "?limit=100"],
    "/api/uploads/{upload_id}": [""],
    "/api/uploads/{upload_id}/analysis": [""],
    "/api/uploads/{upload_id}/network": ["", "?include_unflagged=true&limit=200"],
    "/api/uploads/{upload_id}/employees": [f"?limit={MAX_PAGE}", f"?flagged=true&limit={MAX_PAGE}"],
    "/api/uploads/{upload_id}/payee-list": ["", "?flagged=true"],
    "/api/uploads/{upload_id}/payee-list.csv": ["", "?flagged=true"],
    "/api/employees/{employee_id}": [""],
    "/api/employees/{employee_id}/reviews": [""],
    "/api/review/reason-codes": [""],
    "/api/banks": [""],
    "/api/me": [""],
}
# Routes meant to show names to signed-in staff (FR-022, FR-023, FR-026). All others must not.
SHOWS_NAMES = {
    "/api/uploads/{upload_id}/employees",
    "/api/employees/{employee_id}",
    "/api/uploads/{upload_id}/payee-list.csv",
}


def test_the_privacy_sweep_lists_every_get_route():
    gets = {path for method, path in api_routes() if method == "GET"}
    assert set(GET_CALLS) == gets, "add the new GET route to GET_CALLS"
    assert SHOWS_NAMES <= gets


def _reviewed(client, ids) -> None:
    """Give the case two decisions with an account number in each note, so history has content."""
    url = f"/api/employees/{ids['employee_id']}/review"
    steps = [
        (AUDITOR, review_body(status="ESCALATED", reason_code="NEEDS_HR_CONFIRMATION")),
        (APPROVER, review_body(expected_status="ESCALATED", reason_code="CONFIRMED_BY_HR")),
    ]
    for user, body in steps:
        r = client.patch(url, headers=api_t.as_(user), json=body)
        assert r.status_code == 200, r.text[:300]


def app_logs(caplog) -> List[str]:
    """What the app and its server log; the test client's own `httpx` log lines are left out."""
    return [rec.getMessage() for rec in caplog.records if not rec.name.startswith(("httpx", "asyncio"))]


def _check(r, where: str, names: bool) -> None:
    assert_no_unmasked_accounts(r.text, names=api_t.SAMPLE_NAMES if names else ())
    assert_no_unmasked_accounts(dict(r.headers)), where


def test_every_get_response_is_masked_and_names_stay_where_they_belong(client, repo, ids, caplog):
    _reviewed(client, ids)
    every_employee = [
        {"upload_id": ids["upload_id"], "employee_id": e.id} for e in repo._state.employees[ids["upload_id"]]
    ]
    audit_before = len(repo.audit_log)
    csv_calls = 0
    with caplog.at_level(logging.DEBUG):
        for path, queries in GET_CALLS.items():
            targets = every_employee if "{employee_id}" in path else [ids]
            for target in targets:
                for query in queries:
                    r = client.get(path.format(**target) + query, headers=api_t.as_(ADMIN))
                    assert r.status_code == 200, (path, query, r.text[:300])
                    _check(r, path, names=path not in SHOWS_NAMES)
                    csv_calls += path.endswith(".csv")
    # reads write no audit row; only the CSV export does (FR-044)
    assert len(repo.audit_log) - audit_before == csv_calls
    assert_no_unmasked_accounts(app_logs(caplog), names=api_t.SAMPLE_NAMES)


def test_names_and_accounts_really_are_in_the_sample():
    """Guards the sweep: if the sample lost its names or accounts, the sweep would prove nothing."""
    assert len(api_t.SAMPLE_NAMES) == 100
    assert find_unmasked_accounts(api_t.SAMPLE.decode(), names=api_t.SAMPLE_NAMES)


def _error_calls(ids) -> List[Tuple[str, str, Optional[dict], int]]:
    upload, employee = ids["upload_id"], ids["employee_id"]
    review = f"/api/employees/{employee}/review"
    calls: List[Tuple[str, str, Optional[dict], int]] = []
    # 404 on every GET route that takes an id
    for path in GET_CALLS:
        if "{" in path:
            calls.append(("GET", path.format(upload_id=MISSING, employee_id=MISSING), None, 404))
    calls += [
        ("PATCH", f"/api/employees/{MISSING}/review", review_body(), 404),
        # 422: a malformed id, or a query value that looks like an account number
        ("GET", f"/api/employees/{ACCOUNT_LIKE}", None, 422),
        ("GET", f"/api/uploads/{ACCOUNT_LIKE}/employees", None, 422),
        ("GET", f"/api/uploads?limit={ACCOUNT_LIKE}", None, 422),
        ("GET", f"/api/uploads/{upload}/employees?rule={ACCOUNT_LIKE}", None, 422),
        ("GET", f"/api/uploads/{upload}/employees?classification={ACCOUNT_LIKE}", None, 422),
        ("GET", f"/api/uploads/{upload}/payee-list.csv?review_status={ACCOUNT_LIKE}", None, 422),
        ("GET", f"/api/uploads/{upload}/network?limit={ACCOUNT_LIKE}", None, 422),
        # 422 on the review body: every field given an account-like value
        ("PATCH", review, review_body(status=ACCOUNT_LIKE), 422),
        ("PATCH", review, review_body(expected_status=ACCOUNT_LIKE), 422),
        ("PATCH", review, review_body(reason_code=ACCOUNT_LIKE), 422),
        ("PATCH", review, review_body(note=ACCOUNT_LIKE * 300), 422),
        # 409: a stale screen, with an account number in the note
        ("PATCH", review, review_body(expected_status="CLEARED"), 409),
    ]
    return calls


def test_error_responses_and_their_logs_never_echo_an_account_number(client, repo, ids, caplog):
    with caplog.at_level(logging.DEBUG):
        for method, url, body, status in _error_calls(ids):
            r = client.request(method, url, headers=api_t.as_(APPROVER), json=body)
            api_t.assert_error(r, status)
            assert_no_unmasked_accounts(r.text, names=api_t.SAMPLE_NAMES)
    assert_no_unmasked_accounts(app_logs(caplog), names=api_t.SAMPLE_NAMES)
    assert repo.audit_log[1:] == []  # only the upload's own row
    assert repo.get_employee(ids["employee_id"]).review_status == "OPEN"


# --- 3. Audit sweep (FR-044) -----------------------------------------------------------------------

# Every route that changes data, plus the CSV export, and the audit action it writes.
AUDITED: Dict[Route, str] = {
    ("POST", "/api/uploads"): "upload.created",
    ("PATCH", "/api/employees/{employee_id}/review"): "employee.reviewed",
    ("GET", "/api/uploads/{upload_id}/payee-list.csv"): "payee_list.exported",
}
AUDIT_ACTOR = {"POST": AUDITOR, "PATCH": AUDITOR, "GET": APPROVER}


def test_the_audit_sweep_lists_every_write():
    writes = {route for route in api_routes() if route[0] != "GET"}
    assert writes <= set(AUDITED), "add the new write route to AUDITED"
    assert set(AUDITED) <= api_routes()


@pytest.mark.parametrize("route", sorted(AUDITED), ids=lambda r: f"{r[0]} {r[1]}")
def test_each_write_adds_one_masked_audit_row(client, repo, ids, route):
    method, path = route
    user = AUDIT_ACTOR[method]
    before = len(repo.audit_log)
    r = call(client, method, path, user, ids)
    assert r.status_code in (200, 202), r.text[:300]
    added = repo.audit_log[before:]
    assert [(e.action, e.actor_id) for e in added] == [(AUDITED[route], user)]
    [entry] = added
    target = r.json()["id"] if method == "POST" else ids["employee_id" if method == "PATCH" else "upload_id"]
    assert entry.target_id == target
    assert_no_unmasked_accounts([entry.before, entry.after], names=api_t.SAMPLE_NAMES)


def test_rejected_writes_add_no_audit_row(client, repo, ids):
    before = len(repo.audit_log)
    review = f"/api/employees/{ids['employee_id']}/review"
    refused = [
        client.patch(review, headers=api_t.as_(ADMIN), json=review_body()),  # 403
        client.patch(review, headers=api_t.as_(AUDITOR), json=review_body(reason_code=None)),  # 422
        client.patch(review, headers=api_t.as_(AUDITOR), json=review_body(expected_status="CLEARED")),  # 409
        api_t.post_upload(client, content=api_t.csv_with(["E-1,Test One,Works,oops,9900000001,Access"])),  # 400
        api_t.post_upload(client, pay_period="2026-11-15"),  # 422
        client.get(f"/api/uploads/{MISSING}/payee-list.csv", headers=api_t.as_(APPROVER)),  # 404
    ]
    assert [r.status_code for r in refused] == [403, 422, 409, 400, 422, 404]
    assert len(repo.audit_log) == before


# --- 4. Malformed uploads through the API (FR-002, NFR-004) -----------------------------------------
# Missing and badly formed pay_period, and oversized files, are in test_api.py.

HEADER = b"id,name,department,salary,bank_account,bank_name\n"


@pytest.mark.parametrize(
    ("content", "issue"),
    [
        (b"", "empty"),
        (b"\n\n", "empty"),
        (HEADER + "E-1,Tést Óne,Works,250000,9900000001,Access\n".encode("latin-1"), "encoding"),
        (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)), "encoding"),  # an image
        (b"PK\x03\x04\x14\x00\x06\x00\x08\x00" + b"\xff" * 64, "encoding"),  # a zip (e.g. .xlsx)
        (HEADER, "no_rows"),
        (HEADER + b"\n\n", "no_rows"),
    ],
    ids=["empty", "blank-lines", "latin-1", "png", "zip", "header-only", "header-and-blank-lines"],
)
def test_malformed_upload_is_400_stores_nothing_and_echoes_nothing(client, repo, content, issue):
    r = api_t.post_upload(client, content=content)
    body = api_t.assert_error(r, 400)
    assert [e["type"] for e in body["errors"]] == [issue]
    assert repo.list_uploads(10, 0)[1] == 0 and repo.audit_log == []
    assert "9900000001" not in r.text and "Óne" not in r.text
    assert not re.search(r"[\x00-\x08\x0e-\x1f]", r.text)  # no raw bytes from the file


def test_nul_bytes_are_refused_on_every_python_version(client, repo):
    # Python 3.11+ csv accepts NUL; Postgres text cannot store it, so the parser refuses it.
    r = api_t.post_upload(client, content=HEADER + b"E-1,Test\x00One,Works,250000,9900000001,Access\n")
    body = api_t.assert_error(r, 400)
    assert [e["type"] for e in body["errors"]] == ["malformed_csv"]
    assert repo.list_uploads(10, 0)[1] == 0 and repo.audit_log == []
    assert "9900000001" not in r.text
