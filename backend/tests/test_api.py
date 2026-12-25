"""API endpoints: uploads, analysis, employees, banks, audit (PRO-31).

FR-001 to FR-005, FR-022, FR-035, FR-044, NFR-003, NFR-004, NFR-008, NFR-011, NFR-017.
Token verification is covered by test_deps.py; here `current_user` is replaced by
a header-driven stand-in, while the real `require_role` checks still run.
Synthetic data only. The in-memory repository stands in for Supabase.
"""

from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app import main
from app.api import common
from app.api import uploads as uploads_api
from app.config import get_settings
from app.db.repository import UTC, InMemoryRepository
from app.deps import CurrentUser, current_user, limiter
from app.domain.detection import analyze
from app.domain.parsing import Bank, BankDirectory, parse_payroll
from app.services import audit
from app.services.jobs import as_of_for
from tests.privacy import assert_no_unmasked_accounts

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import make_sample  # noqa: E402

SAMPLE = (ROOT / "sample_data" / "payroll_100.csv").read_bytes()
PAY_PERIOD = "2026-11-01"
BANKS = [Bank(code, name) for name, code in make_sample.BANKS] + [Bank("TEST-OLD", "Closed Test Bank", active=False)]
ROLES = {
    "auditor-1": {"auditor"},
    "approver-1": {"approver"},
    "admin-1": {"admin"},
    "nobody-1": set(),
}
SAMPLE_NAMES = [r.name for r in parse_payroll(SAMPLE, as_of_for(date(2026, 11, 1)), BankDirectory(BANKS)).rows]


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


def fake_user(request: Request) -> CurrentUser:
    user_id = request.headers.get("x-test-user")
    if user_id not in ROLES:
        raise HTTPException(status_code=401, detail="Invalid or missing access token")
    request.state.user_id = user_id  # rate-limit key, as current_user sets it
    return CurrentUser(id=user_id, roles=frozenset(ROLES[user_id]))


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def repo(clock):
    return InMemoryRepository(clock=clock, banks=BANKS)


@pytest.fixture
def client(repo):
    main.app.dependency_overrides[common.get_repository] = lambda: repo
    main.app.dependency_overrides[current_user] = fake_user
    limiter.reset()
    yield TestClient(main.app, raise_server_exceptions=False)
    main.app.dependency_overrides.clear()
    limiter.reset()


def as_(user) -> dict:
    return {} if user is None else {"x-test-user": user}


def post_upload(client, content=SAMPLE, pay_period=PAY_PERIOD, user="auditor-1", filename="payroll.csv"):
    data = {} if pay_period is None else {"pay_period": pay_period}
    return client.post("/api/uploads", headers=as_(user), files={"file": (filename, content, "text/csv")}, data=data)


def csv_with(rows):
    header = "id,name,department,salary,bank_account,bank_name\n"
    return (header + "".join(r + "\n" for r in rows)).encode()


def assert_error(r, status):
    body = r.json()
    assert r.status_code == status, body
    assert body["status_code"] == status and body["error_id"]
    return body


# --- Create upload (FR-001 to FR-004, FR-044) ----------------------------------------------------


def test_upload_is_stored_analysed_and_audited(client, repo, caplog):
    with caplog.at_level(logging.INFO):
        r = post_upload(client, filename="C:\\Users\\someone\\payroll.csv")
    assert r.status_code == 202, r.json()
    body = r.json()
    assert body["status"] == "queued" and body["attempts"] == 0  # as queued, before the job ran
    assert (body["filename"], body["pay_period"], body["total_rows"]) == ("payroll.csv", PAY_PERIOD, 100)
    assert not {"created_by", "lease_expires_at", "columns"} & set(body)

    status = client.get(f"/api/uploads/{body['id']}", headers=as_("approver-1")).json()
    assert (status["status"], status["attempts"], status["error"]) == ("completed", 1, None)

    entries = repo.audit_log
    assert [(e.action, e.target_type, e.target_id, e.actor_id) for e in entries] == [
        ("upload.created", "upload", body["id"], "auditor-1")
    ]
    assert entries[0].after["total_rows"] == 100 and entries[0].after["pay_period"] == PAY_PERIOD
    assert_no_unmasked_accounts([e.after for e in entries], names=SAMPLE_NAMES)
    assert_no_unmasked_accounts(caplog.text, names=SAMPLE_NAMES)


def test_upload_reports_rows_accepted_with_warnings(client):
    r = post_upload(
        client,
        csv_with(
            [
                "E-1,Test One,Works,250000,9900000001,Access",
                "E-2,Test Two,Works,0,9900000002,Unlisted Test Bank",
                "E-3,Test Three,Works,250000,9900000003,Closed Test Bank",
            ]
        ),
    )
    assert r.status_code == 202, r.json()
    body = r.json()
    assert [(w["row"], w["type"]) for w in body["warnings"]] == [
        (2, "unknown_bank"),
        (2, "zero_salary"),
        (3, "inactive_bank"),
    ]
    assert all(w["message"] for w in body["warnings"])
    assert body["quality"]["unknown_bank"] == 1 and body["quality"]["inactive_bank"] == 1
    assert "Unlisted Test Bank" not in r.text  # warnings name the column, never the value


def test_rejected_file_lists_problems_without_values_and_stores_nothing(client, repo):
    r = post_upload(
        client,
        csv_with(["E-1,Test One,Works,not-a-salary,9900000001,Access", "E-2,Test Two,Works,250000,12345,Access"]),
    )
    body = assert_error(r, 400)
    assert body["total_errors"] == 2
    assert [(e["row"], e["column"], e["type"]) for e in body["errors"]] == [
        (1, "salary", "invalid_number"),
        (2, "bank_account", "not_10_digits"),
    ]
    assert "not-a-salary" not in r.text and "Test One" not in r.text and "12345" not in r.text
    assert repo.list_uploads(10, 0) == ([], 0)
    assert repo.audit_log == []


@pytest.mark.parametrize("value", [None, "2026-11", "2026-11-15", "2026-13-01", "next month", "2026-02-30"])
def test_pay_period_must_be_a_month_start(client, repo, value):
    r = post_upload(client, pay_period=value)
    body = assert_error(r, 422)
    assert any("pay_period" in (e.get("loc") or []) for e in body["detail"])
    if value:
        assert value not in r.text
    assert repo.list_uploads(10, 0)[1] == 0


def test_oversized_file_is_413(client, repo, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)  # cap 0 bytes: any file is too big
    body = assert_error(post_upload(client), 413)
    assert "MB" in body["detail"]
    assert repo.list_uploads(10, 0)[1] == 0


def test_oversized_request_is_refused_by_content_length(client, repo, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    big = b"x" * (main.MULTIPART_OVERHEAD + 10)
    assert_error(post_upload(client, content=big), 413)
    assert repo.list_uploads(10, 0)[1] == 0


@pytest.mark.parametrize("user, status", [("approver-1", 403), ("admin-1", 403), ("nobody-1", 403), (None, 401)])
def test_only_auditors_upload(client, repo, user, status):
    assert_error(post_upload(client, user=user), status)
    assert repo.list_uploads(10, 0)[1] == 0


def test_sixth_upload_in_a_minute_is_429(client):
    small = csv_with(["E-1,Test One,Works,250000,9900000001,Access"])
    codes = [post_upload(client, small).status_code for _ in range(6)]
    assert codes == [202] * 5 + [429]
    body = assert_error(post_upload(client, small), 429)
    assert body["detail"] == "Too many requests, try again shortly"


def test_safe_filename():
    assert uploads_api.safe_filename("../../etc/passwd") == "passwd"
    assert uploads_api.safe_filename("a\\b\\pay\x00roll.csv") == "payroll.csv"
    assert uploads_api.safe_filename("") == "upload.csv"
    assert len(uploads_api.safe_filename("x" * 400 + ".csv")) == 255


# --- List and status (FR-005) -------------------------------------------------------------------


def test_list_uploads_newest_first_with_paging(client, repo, clock):
    ids = []
    for _ in range(3):
        ids.append(post_upload(client, csv_with(["E-1,Test One,Works,250000,9900000001,Access"])).json()["id"])
        clock.now += timedelta(seconds=1)
    r = client.get("/api/uploads?limit=2&offset=0", headers=as_("admin-1"))
    page = r.json()
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 0)
    assert [u["id"] for u in page["items"]] == [ids[2], ids[1]]
    assert client.get("/api/uploads?limit=2&offset=2", headers=as_("admin-1")).json()["items"][0]["id"] == ids[0]
    assert_error(client.get("/api/uploads?limit=101", headers=as_("admin-1")), 422)
    assert_error(client.get("/api/uploads", headers=as_("nobody-1")), 403)


def test_status_read_recovers_an_expired_lease(client, repo, clock, monkeypatch):
    monkeypatch.setattr(uploads_api, "utc_now", clock)
    parsed = parse_payroll(SAMPLE, as_of_for(date(2026, 11, 1)), BankDirectory(BANKS))
    upload = repo.create_upload("p.csv", date(2026, 11, 1), parsed.rows, parsed.columns)
    repo.claim(upload.id, 300, 3)  # a worker took it and died
    assert client.get(f"/api/uploads/{upload.id}", headers=as_("auditor-1")).json()["status"] == "processing"
    clock.now += timedelta(seconds=301)
    body = client.get(f"/api/uploads/{upload.id}", headers=as_("auditor-1")).json()
    assert body["status"] == "queued"  # requeued in this response; the run happens after it
    after = client.get(f"/api/uploads/{upload.id}", headers=as_("auditor-1")).json()
    assert (after["status"], after["attempts"]) == ("completed", 2)


def test_status_read_runs_a_stranded_queued_upload(client, repo, clock, monkeypatch):
    monkeypatch.setattr(uploads_api, "utc_now", clock)
    parsed = parse_payroll(SAMPLE, as_of_for(date(2026, 11, 1)), BankDirectory(BANKS))
    upload = repo.create_upload("p.csv", date(2026, 11, 1), parsed.rows, parsed.columns)
    clock.now += timedelta(seconds=301)  # stored, then the process restarted before it ran
    client.get(f"/api/uploads/{upload.id}", headers=as_("auditor-1"))
    assert repo.get_upload(upload.id).status == "completed"


def test_startup_recovery_runs_queued_jobs_and_never_raises(repo, monkeypatch, caplog):
    parsed = parse_payroll(SAMPLE, as_of_for(date(2026, 11, 1)), BankDirectory(BANKS))
    upload = repo.create_upload("p.csv", date(2026, 11, 1), parsed.rows, parsed.columns)
    monkeypatch.setattr(common, "get_repository", lambda: repo)
    main.recover_jobs()
    assert repo.get_upload(upload.id).status == "completed"

    def broken():
        raise ConnectionError("db down 9900000001")

    monkeypatch.setattr(common, "get_repository", broken)
    with caplog.at_level(logging.ERROR):
        main.recover_jobs()
    assert "Startup recovery failed (ConnectionError)" in caplog.text
    assert "9900000001" not in caplog.text


# --- Unknown ids and the error envelope (NFR-017) ----------------------------------------------------

MISSING = "99999999-9999-4999-8999-999999999999"


@pytest.mark.parametrize(
    "path",
    [
        f"/api/uploads/{MISSING}",
        f"/api/uploads/{MISSING}/analysis",
        f"/api/uploads/{MISSING}/employees",
        f"/api/employees/{MISSING}",
    ],
)
def test_unknown_ids_are_404(client, path):
    body = assert_error(client.get(path, headers=as_("auditor-1")), 404)
    assert body["detail"].endswith("not found")


def test_malformed_ids_are_422_without_echo(client):
    r = client.get("/api/uploads/9900000001-oops", headers=as_("auditor-1"))
    assert_error(r, 422)
    assert "9900000001" not in r.text


def test_unknown_route_uses_the_envelope(client):
    assert_error(client.get("/api/nope", headers=as_("auditor-1")), 404)


# --- Analysis summary ---------------------------------------------------------------------------


def test_analysis_matches_detection(client):
    upload_id = post_upload(client).json()["id"]
    r = client.get(f"/api/uploads/{upload_id}/analysis", headers=as_("approver-1"))
    assert r.status_code == 200, r.json()
    body = r.json()
    parsed = parse_payroll(SAMPLE, as_of_for(date(2026, 11, 1)), BankDirectory(BANKS))
    expected = analyze(parsed.records(), as_of_for(date(2026, 11, 1)), columns=parsed.columns).summary
    for key in (
        "as_of",
        "total_employees",
        "flagged_count",
        "classification_counts",
        "fraud_breakdown",
        "department_breakdown",
        "rules_skipped",
    ):
        assert body[key] == expected[key], key
    assert body["estimated_annual_exposure"] == pytest.approx(expected["estimated_annual_exposure"])
    assert body["upload_id"] == upload_id and body["processed_at"] and body["analysis_duration_seconds"] >= 0
    assert body["as_of"] == "2026-11-30"


def test_analysis_before_completion_is_409(client, repo):
    parsed = parse_payroll(SAMPLE, as_of_for(date(2026, 11, 1)), BankDirectory(BANKS))
    upload = repo.create_upload("p.csv", date(2026, 11, 1), parsed.rows, parsed.columns)
    body = assert_error(client.get(f"/api/uploads/{upload.id}/analysis", headers=as_("auditor-1")), 409)
    assert "queued" in body["detail"]


# --- Employees (FR-022, NFR-003, NFR-008) ------------------------------------------------------------


@pytest.fixture
def analysed(client):
    return post_upload(client).json()["id"]


def employees(client, upload_id, query=""):
    r = client.get(f"/api/uploads/{upload_id}/employees{query}", headers=as_("auditor-1"))
    assert r.status_code == 200, r.json()
    return r.json()


def test_employee_list_masks_accounts_and_pages(client, analysed):
    first = employees(client, analysed, "?limit=40")
    assert (first["total"], first["limit"], first["offset"], len(first["items"])) == (100, 40, 0, 40)
    assert [e["row_number"] for e in first["items"]] == list(range(1, 41))
    assert all(e["bank_account"].startswith("******") and len(e["bank_account"]) == 10 for e in first["items"])
    assert_no_unmasked_accounts(first)
    item = first["items"][0]
    assert {"id", "upload_id", "department", "red_flags", "rules", "review_status", "review_note"} <= set(item)
    assert "ministry" not in item
    last = employees(client, analysed, "?limit=40&offset=80")
    assert len(last["items"]) == 20


def test_employee_filters_and_sort(client, analysed):
    flagged = employees(client, analysed, "?flagged=true&limit=500")
    assert flagged["total"] > 0 and all(e["classification"] != "VERIFIED" for e in flagged["items"])
    high = employees(client, analysed, "?classification=HIGH_RISK&limit=500")
    assert all(e["classification"] == "HIGH_RISK" for e in high["items"])
    shared = employees(client, analysed, "?rule=SHARED_ACCOUNT&limit=500")
    assert shared["total"] > 0 and all("SHARED_ACCOUNT" in e["rules"] for e in shared["items"])
    assert employees(client, analysed, "?review_status=CLEARED")["total"] == 0
    by_score = employees(client, analysed, "?sort_by=fraud_score&sort_order=desc&limit=500")["items"]
    scores = [e["fraud_score"] for e in by_score]
    assert scores == sorted(scores, reverse=True)
    assert_no_unmasked_accounts(by_score)


@pytest.mark.parametrize(
    "query",
    [
        "?limit=501",
        "?limit=0",
        "?offset=-1",
        "?classification=GHOST",
        "?review_status=DONE",
        "?sort_by=name",
        "?rule=shared;drop",
    ],
)
def test_employee_query_limits(client, analysed, query):
    assert_error(client.get(f"/api/uploads/{analysed}/employees{query}", headers=as_("auditor-1")), 422)


def test_employee_detail_matches_the_list_item(client, analysed):
    item = employees(client, analysed, "?rule=SHARED_ACCOUNT&limit=1")["items"][0]
    r = client.get(f"/api/employees/{item['id']}", headers=as_("admin-1"))
    assert r.status_code == 200 and r.json() == item
    assert_no_unmasked_accounts(r.json())


def test_reads_need_a_role(client, analysed):
    for path in (f"/api/uploads/{analysed}", f"/api/uploads/{analysed}/employees", "/api/banks"):
        assert_error(client.get(path, headers=as_("nobody-1")), 403)
        assert_error(client.get(path), 401)


# --- Banks (FR-035) ---------------------------------------------------------------------------------


def test_banks_lists_active_banks_by_name(client):
    body = client.get("/api/banks", headers=as_("approver-1")).json()
    names = [b["name"] for b in body["items"]]
    assert names == sorted(names, key=str.casefold)
    assert "Closed Test Bank" not in names and len(names) == len(make_sample.BANKS)
    assert set(body["items"][0]) == {"code", "name"}


# --- Audit writer (FR-044) -------------------------------------------------------------------------


def test_audit_masks_values_and_rejects_unknown_actions(repo):
    entry = audit.record(
        repo,
        action="employee.reviewed",
        target_type="employee",
        target_id="e-1",
        actor_id="auditor-1",
        before={"review_status": "OPEN"},
        after={"review_status": "CLEARED", "note": "paid into 9900000001", "items": ["0123456789"]},
    )
    assert entry.after == {"review_status": "CLEARED", "note": "paid into ******0001", "items": ["******6789"]}
    assert repo.audit_log == [entry]
    with pytest.raises(ValueError):
        audit.record(repo, action="upload.deleted", target_type="upload")
    assert len(repo.audit_log) == 1
