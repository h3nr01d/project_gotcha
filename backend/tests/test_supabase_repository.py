"""Supabase repository: the queries it sends (PRO-30).

A recording stand-in replaces the Supabase client, so these tests check query
construction (filters, pagination, chunking, RPC arguments), not a live database.
Synthetic data only.
"""

from __future__ import annotations

from datetime import date, datetime

import pytest

from app.db.repository import UTC, AuditEntry, EmployeeQuery
from app.db.supabase_repository import INSERT_CHUNK, READ_PAGE, SupabaseRepository
from app.domain.detection import EmployeeResult
from app.domain.parsing import EmployeeRow
from tests.privacy import assert_no_unmasked_accounts

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
UPLOAD_ID = "11111111-1111-4111-8111-111111111111"


class Response:
    def __init__(self, data, count=None):
        self.data, self.count = data, count


class Query:
    def __init__(self, client, target, payload=None):
        self.client, self.target, self.payload, self.ops = client, target, payload, []

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.ops.append((name, args, kwargs))
            return self

        return record

    def execute(self):
        self.client.log.append(self)
        return self.client.respond(self)

    def op(self, name):
        return [(a, k) for n, a, k in self.ops if n == name]


class FakeClient:
    def __init__(self, respond=None):
        self.log = []
        self.respond = respond or (lambda q: Response([]))

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, params):
        return Query(self, f"rpc:{name}", params)


def upload_row(**overrides):
    row = {
        "id": UPLOAD_ID,
        "filename": "payroll.csv",
        "pay_period": "2026-11-01",
        "total_rows": 3,
        "source_columns": ["employee_ref", "salary"],
        "status": "processing",
        "attempts": 1,
        "lease_expires_at": "2026-12-01T09:05:00+00:00",
        "error": None,
        "created_by": None,
        "created_at": "2026-12-01T08:59:00Z",
        "completed_at": None,
    }
    row.update(overrides)
    return row


def employee_row(n):
    return EmployeeRow(
        row_number=n,
        employee_ref=f"EMP-{n}",
        name=f"Test Person {n}",
        department="Works",
        salary=250000.0,
        bank_account=f"99{n:08d}",
        bank_name="Example Bank",
        bank_code="TEST-001",
        biometric_id=None,
        attendance_rate=None,
        employment_date=date(2015, 3, 1),
    )


def repo(client):
    return SupabaseRepository(client, clock=lambda: NOW)


# --- Uploads and jobs -----------------------------------------------------------------------------


def test_claim_calls_claim_upload_and_parses_the_row():
    client = FakeClient(lambda q: Response([upload_row()]))
    upload = repo(client).claim(UPLOAD_ID, 300, 3)
    q = client.log[0]
    assert q.target == "rpc:claim_upload"
    assert q.payload == {"p_upload_id": UPLOAD_ID, "p_lease_seconds": 300, "p_max_attempts": 3}
    assert (upload.status, upload.attempts, upload.pay_period) == ("processing", 1, date(2026, 11, 1))
    assert upload.columns == frozenset({"employee_ref", "salary"})
    assert upload.created_at == datetime(2026, 12, 1, 8, 59, tzinfo=UTC)


def test_claim_returns_none_when_nothing_was_claimed():
    assert repo(FakeClient()).claim(UPLOAD_ID, 300, 3) is None


def test_create_upload_inserts_the_upload_then_employees_in_chunks():
    def respond(q):
        return Response([upload_row(status="queued", attempts=0)] if q.target == "uploads" else [])

    client = FakeClient(respond)
    rows = [employee_row(n) for n in range(1, 1201)]
    repo(client).create_upload("payroll.csv", date(2026, 11, 1), rows, frozenset({"salary", "name"}), "user-1")
    upload_insert = client.log[0].op("insert")[0][0][0]
    assert upload_insert == {
        "filename": "payroll.csv",
        "pay_period": "2026-11-01",
        "total_rows": 1200,
        "source_columns": ["name", "salary"],
        "status": "queued",
        "created_by": "user-1",
    }
    batches = [q.op("insert")[0][0][0] for q in client.log[1:]]
    assert [len(b) for b in batches] == [INSERT_CHUNK, INSERT_CHUNK, 200]
    first = batches[0][0]
    assert first["upload_id"] == UPLOAD_ID and first["department"] == "Works" and "ministry" not in first
    assert first["employment_date"] == "2015-03-01"


def test_create_upload_removes_the_upload_if_rows_fail_to_store():
    def respond(q):
        if q.target == "employees":
            raise ConnectionError("lost")
        return Response([upload_row(status="queued", attempts=0)])

    client = FakeClient(respond)
    with pytest.raises(ConnectionError):
        repo(client).create_upload("p.csv", date(2026, 11, 1), [employee_row(1)], frozenset())
    cleanup = client.log[-1]
    assert cleanup.op("delete") and cleanup.op("eq") == [(("id", UPLOAD_ID), {})]


def test_recover_expired_fails_exhausted_and_requeues_the_rest():
    def respond(q):
        if q.op("lt") == [(("lease_expires_at", NOW.isoformat()), {}), (("attempts", 3), {})]:
            return Response([{"id": "b"}, {"id": "a"}])
        if q.op("gte") and q.op("eq") == [(("status", "processing"), {})]:
            return Response([{"id": "x"}])
        if q.op("gte"):
            return Response([{"id": "y"}])
        return Response([])

    client = FakeClient(respond)
    requeued, failed = repo(client).recover_expired(3)
    assert requeued == ["a", "b"] and failed == ["x", "y"]
    updates = [q.op("update")[0][0][0] for q in client.log]
    assert updates[0]["status"] == "failed" and updates[1]["status"] == "failed"
    assert updates[2] == {"status": "queued", "lease_expires_at": None}


def test_complete_release_and_fail_update_one_upload():
    client = FakeClient()
    r = repo(client)
    r.complete(UPLOAD_ID)
    r.release(UPLOAD_ID, "retrying")
    r.fail(UPLOAD_ID, "gave up")
    changes = [q.op("update")[0][0][0] for q in client.log]
    assert [c["status"] for c in changes] == ["completed", "queued", "failed"]
    assert changes[0]["completed_at"] == NOW.isoformat() and changes[1]["error"] == "retrying"
    assert all(q.op("eq") == [(("id", UPLOAD_ID), {})] for q in client.log)


def test_list_uploads_pages_newest_first():
    client = FakeClient(lambda q: Response([upload_row()], count=7))
    items, total = repo(client).list_uploads(limit=20, offset=40)
    q = client.log[0]
    assert total == 7 and len(items) == 1
    assert q.op("select") == [(("*",), {"count": "exact"})]
    assert q.op("order")[0] == (("created_at",), {"desc": True})
    assert q.op("range") == [((40, 59), {})]


# --- Employees ------------------------------------------------------------------------------------


def db_employee(n, **overrides):
    row = {
        "row_number": n,
        "employee_ref": f"EMP-{n}",
        "department": "Works",
        "salary": "250000.00",
        "bank_account": f"99{n:08d}",
        "bank_code": "TEST-001",
        "bank_name": "Example Bank",
        "biometric_id": None,
        "attendance_rate": "99.80",
        "employment_date": "2015-03-01",
    }
    row.update(overrides)
    return row


def test_load_records_pages_through_every_row():
    def respond(q):
        start, end = q.op("range")[0][0]
        total = READ_PAGE + 3
        return Response([db_employee(n) for n in range(start + 1, min(end + 1, total) + 1)])

    client = FakeClient(respond)
    records = repo(client).load_records(UPLOAD_ID)
    assert len(records) == READ_PAGE + 3
    assert [q.op("range")[0][0] for q in client.log] == [(0, READ_PAGE - 1), (READ_PAGE, 2 * READ_PAGE - 1)]
    assert "name" not in client.log[0].op("select")[0][0][0].split(",")  # detection never reads names
    r = records[0]
    expected = (250000.0, 99.8, date(2015, 3, 1), "TEST-001")
    assert (r.salary, r.attendance_rate, r.employment_date, r.bank_code) == expected


def test_all_employees_pages_without_names_or_notes():
    """The network graph's read (PRO-39): every row, in row order, no names or review notes."""

    def respond(q):
        start, end = q.op("range")[0][0]
        total = READ_PAGE + 2
        return Response(
            [
                db_employee(
                    n,
                    id=f"e-{n}",
                    upload_id=UPLOAD_ID,
                    fraud_score="80",
                    classification="HIGH_RISK",
                    rules=["SHARED_ACCOUNT"],
                    review_status="OPEN",
                )
                for n in range(start + 1, min(end + 1, total) + 1)
            ]
        )

    client = FakeClient(respond)
    rows = repo(client).all_employees(UPLOAD_ID)
    assert len(rows) == READ_PAGE + 2
    q = client.log[0]
    assert q.op("eq")[0][0] == ("upload_id", UPLOAD_ID)
    assert q.op("order")[0][0][0] == "row_number"
    columns = q.op("select")[0][0][0].split(",")
    assert "name" not in columns and "review_note" not in columns
    e = rows[0]
    assert (e.id, e.classification, e.fraud_score, e.rules, e.row.name) == (
        "e-1",
        "HIGH_RISK",
        80,
        ("SHARED_ACCOUNT",),
        "",
    )


def test_write_results_sends_only_analysis_columns_in_one_call():
    results = [
        EmployeeResult(
            employee_ref=f"EMP-{n}",
            row_number=n,
            fraud_score=50,
            classification="HIGH_RISK",
            rules=("SHARED_ACCOUNT",),
            red_flags=({"rule": "SHARED_ACCOUNT", "evidence": "Account ******1234 linked to 5 employees"},),
        )
        for n in (1, 2)
    ]
    client = FakeClient(lambda q: Response(2))
    repo(client).write_results(UPLOAD_ID, results)
    q = client.log[0]
    assert q.target == "rpc:write_analysis_results" and q.payload["p_upload_id"] == UPLOAD_ID
    assert set(q.payload["p_rows"][0]) == {"row_number", "fraud_score", "classification", "red_flags", "rules"}
    assert_no_unmasked_accounts(q.payload)


def test_write_results_detects_rows_that_were_not_updated():
    client = FakeClient(lambda q: Response(1))
    result = EmployeeResult("EMP-1", 1, 0, "VERIFIED", (), ())
    with pytest.raises(RuntimeError):
        repo(client).write_results(UPLOAD_ID, [result, result])


def test_list_employees_applies_filters_sort_and_range():
    row = {**db_employee(7), "name": "Test Person 7", "fraud_score": "95.00", "classification": "HIGH_RISK"}
    row.update(id="22222222-2222-4222-8222-222222222222", upload_id=UPLOAD_ID)
    row.update(red_flags=[{"rule": "SHARED_ACCOUNT"}], rules=["SHARED_ACCOUNT"], review_status="OPEN")
    client = FakeClient(lambda q: Response([row], count=123))
    query = EmployeeQuery(
        limit=50,
        offset=50,
        classification="HIGH_RISK",
        rule="SHARED_ACCOUNT",
        review_status="OPEN",
        flagged_only=True,
        sort_by="fraud_score",
        sort_order="desc",
    )
    result = repo(client).list_employees(UPLOAD_ID, query)
    q = client.log[0]
    assert q.op("eq") == [
        (("upload_id", UPLOAD_ID), {}),
        (("classification", "HIGH_RISK"), {}),
        (("review_status", "OPEN"), {}),
    ]
    assert q.op("neq") == [(("classification", "VERIFIED"), {})]
    assert q.op("contains") == [(("rules", ["SHARED_ACCOUNT"]), {})]
    assert q.op("order") == [(("fraud_score",), {"desc": True}), (("row_number",), {})]
    assert q.op("range") == [((50, 99), {})]
    assert (result.total, result.limit, result.offset) == (123, 50, 50)
    item = result.items[0]
    assert (item.fraud_score, item.classification, item.rules, item.row.name) == (
        95,
        "HIGH_RISK",
        ("SHARED_ACCOUNT",),
        "Test Person 7",
    )


# --- Summary --------------------------------------------------------------------------------------


SUMMARY = {
    "as_of": "2026-11-30",
    "total_employees": 3,
    "flagged_count": 1,
    "classification_counts": {"HIGH_RISK": 1, "REVIEW_REQUIRED": 0, "VERIFIED": 2},
    "estimated_annual_exposure": {"high_risk": 3000000.0, "review_required": 0.0},
    "fraud_breakdown": {"SHARED_ACCOUNT": 1},
    "department_breakdown": [{"department": "Works", "total_employees": 3, "flagged_count": 1}],
    "rules_skipped": [],
    "rule_config": {"weights": {"DR-004": 50}},
}


def test_upsert_summary_targets_one_row_per_upload():
    client = FakeClient()
    repo(client).upsert_summary(UPLOAD_ID, SUMMARY, 0.12345)
    q = client.log[0]
    (row,), kwargs = q.op("upsert")[0]
    assert kwargs == {"on_conflict": "upload_id"}
    assert row["upload_id"] == UPLOAD_ID and row["analysis_duration_seconds"] == 0.123
    assert row["processed_at"] == NOW.isoformat() and row["estimated_annual_exposure"]["high_risk"] == 3000000.0


def test_get_summary_round_trips_and_handles_missing():
    stored = {**SUMMARY, "upload_id": UPLOAD_ID, "analysis_duration_seconds": "0.123", "processed_at": NOW.isoformat()}
    summary = repo(FakeClient(lambda q: Response([stored]))).get_summary(UPLOAD_ID)
    assert summary.data == SUMMARY and summary.analysis_duration_seconds == 0.123
    assert repo(FakeClient()).get_summary(UPLOAD_ID) is None
    assert repo(FakeClient()).get_upload(UPLOAD_ID) is None


# --- Employee detail, banks, audit (PRO-31) ---------------------------------------------------------


def test_get_employee_selects_by_id_with_review_fields():
    row = {**db_employee(3), "id": "e-3", "upload_id": UPLOAD_ID, "name": "Test Person 3", "review_note": "checked"}
    row.update(review_status="CLEARED", reviewed_by="auditor-1", reviewed_at="2026-12-02T10:00:00Z")
    client = FakeClient(lambda q: Response([row]))
    e = repo(client).get_employee("e-3")
    q = client.log[0]
    assert q.target == "employees" and q.op("eq") == [(("id", "e-3"), {})]
    assert {"id", "review_note", "reviewed_by", "reviewed_at"} <= set(q.op("select")[0][0][0].split(","))
    assert (e.id, e.upload_id, e.review_status, e.review_note) == ("e-3", UPLOAD_ID, "CLEARED", "checked")
    assert e.reviewed_at == datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    assert repo(FakeClient()).get_employee("e-404") is None


def test_list_banks_reads_the_bank_table():
    rows = [
        {"code": "TEST-001", "name": "Example Bank", "active": True, "aliases": ["Example"]},
        {"code": "TEST-002", "name": "Old Bank", "active": False, "aliases": None},
    ]
    client = FakeClient(lambda q: Response(rows))
    banks = repo(client).list_banks()
    assert client.log[0].target == "banks"
    assert [(b.code, b.active, b.aliases) for b in banks] == [("TEST-001", True, ("Example",)), ("TEST-002", False, ())]


def test_append_audit_inserts_one_row():
    client = FakeClient()
    entry = AuditEntry("upload.created", "upload", UPLOAD_ID, "auditor-1", None, {"total_rows": 3})
    repo(client).append_audit(entry)
    q = client.log[0]
    assert q.target == "audit_log"
    assert q.op("insert")[0][0][0] == {
        "actor_id": "auditor-1",
        "action": "upload.created",
        "target_type": "upload",
        "target_id": UPLOAD_ID,
        "before": None,
        "after": {"total_rows": 3},
    }


# --- Review (PRO-38) ----------------------------------------------------------------------------

EMPLOYEE_ID = "22222222-2222-4222-8222-222222222222"


@pytest.mark.parametrize("returned, applied", [(True, True), (False, False), (None, False)])
def test_review_employee_calls_the_transactional_rpc(returned, applied):
    client = FakeClient(lambda q: Response(returned))
    entry = AuditEntry(
        "employee.reviewed",
        "employee",
        EMPLOYEE_ID,
        "approver-1",
        {"review_status": "OPEN", "review_note": None},
        {"review_status": "CLEARED", "review_note": "ok", "reviewed_at": NOW.isoformat()},
    )
    result = repo(client).review_employee(
        EMPLOYEE_ID, "OPEN", "CLEARED", "VERIFIED_IN_PERSON", "ok", "approver-1", NOW, entry
    )
    assert result is applied
    [q] = client.log
    assert q.target == "rpc:review_employee"
    assert q.payload == {
        "p_employee_id": EMPLOYEE_ID,
        "p_expected": "OPEN",
        "p_status": "CLEARED",
        "p_reason": "VERIFIED_IN_PERSON",
        "p_note": "ok",
        "p_reviewer": "approver-1",
        "p_reviewed_at": NOW.isoformat(),
        "p_audit_before": entry.before,
        "p_audit_after": entry.after,
    }


def test_list_audit_filters_and_orders_oldest_first():
    rows = [
        {
            "actor_id": "auditor-1",
            "action": "employee.reviewed",
            "target_type": "employee",
            "target_id": EMPLOYEE_ID,
            "before": {"review_status": "OPEN"},
            "after": {"review_status": "ESCALATED"},
            "created_at": "2026-12-01T09:00:00+00:00",
        }
    ]
    client = FakeClient(lambda q: Response(rows))
    [entry] = repo(client).list_audit("employee", EMPLOYEE_ID, "employee.reviewed")
    assert (entry.actor_id, entry.after, entry.created_at) == ("auditor-1", {"review_status": "ESCALATED"}, NOW)
    q = client.log[0]
    assert q.target == "audit_log"
    assert [a for a, _ in q.op("eq")] == [
        ("target_type", "employee"),
        ("target_id", EMPLOYEE_ID),
        ("action", "employee.reviewed"),
    ]
    assert [a for a, _ in q.op("order")] == [("created_at",), ("id",)]
