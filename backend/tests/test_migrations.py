"""Migrations against a real Postgres (PRO-27; NFR-001, NFR-005, FR-004, DEC-006).

Skipped unless GOTCHA_TEST_DATABASE_URL points at a Postgres server where the
user may create databases (CI starts one as a service container). Each test
module run creates its own throwaway database, so the URL's own database is
never touched.

Supabase-provided objects are stubbed: the `auth.users` table, the `anon`,
`authenticated` and `service_role` roles, and Supabase's default grants on
`public`. Keeping the default grants means the lockdown in the migrations is
tested against what a real project would otherwise allow.

Synthetic data only.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import pytest

from app.db import supabase_repository as sr
from app.domain.parsing import Bank, BankDirectory, _bank_key

DATABASE_URL = os.environ.get("GOTCHA_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="GOTCHA_TEST_DATABASE_URL not set")

psycopg = pytest.importorskip("psycopg") if DATABASE_URL else None

MIGRATIONS = sorted((Path(__file__).resolve().parents[2] / "supabase" / "migrations").glob("*.sql"))

SUPABASE_STUB = """
do $$
begin
  if not exists (select from pg_roles where rolname = 'anon') then create role anon nologin; end if;
  if not exists (select from pg_roles where rolname = 'authenticated') then create role authenticated nologin; end if;
  if not exists (select from pg_roles where rolname = 'service_role') then
    create role service_role nologin bypassrls;
  end if;
end $$;
create schema auth;
create table auth.users (id uuid primary key);
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;
alter default privileges in schema public grant execute on functions to anon, authenticated, service_role;
"""

# Supabase stopped granting new tables to its API roles by default; projects made since then look like this.
SUPABASE_STUB_NO_TABLE_GRANTS = "\n".join(
    line for line in SUPABASE_STUB.splitlines() if "grant all on tables" not in line
)


def run_sql(conn, sql: str) -> None:
    with conn.cursor() as cur:
        cur.execute(sql)


@pytest.fixture(scope="module")
def database():
    """A fresh database name with the Supabase stub, dropped afterwards."""
    yield from fresh_database(SUPABASE_STUB)


def fresh_database(stub: str):
    name = f"gotcha_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'create database "{name}"')
    url = psycopg.conninfo.make_conninfo(DATABASE_URL, dbname=name)
    with psycopg.connect(url, autocommit=True) as conn:
        run_sql(conn, stub)
    yield url
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'drop database if exists "{name}" with (force)')


@pytest.fixture(scope="module")
def db(database):
    """All migrations applied in order; a connection as the database owner."""
    with psycopg.connect(database, autocommit=True) as conn:
        for path in MIGRATIONS:
            run_sql(conn, path.read_text())
        yield conn


def columns(conn, table: str) -> dict:
    rows = conn.execute(
        "select column_name, is_nullable from information_schema.columns "
        "where table_schema = 'public' and table_name = %s",
        (table,),
    ).fetchall()
    return {name: nullable == "YES" for name, nullable in rows}


def new_upload(conn, pay_period="2026-11-01") -> str:
    return str(
        conn.execute(
            "insert into public.uploads (filename, pay_period, total_rows, source_columns) "
            "values ('synthetic.csv', %s, 2, '{salary,bank_account}') returning id",
            (pay_period,),
        ).fetchone()[0]
    )


def add_employees(conn, upload_id: str) -> None:
    conn.execute(
        "insert into public.employees (upload_id, row_number, employee_ref, name, department, salary, "
        "bank_account, bank_name, bank_code) values "
        "(%s, 1, 'E-1', 'Test One', 'Works', 250000, '9900000001', 'Example Bank', 'TEST-001'), "
        "(%s, 2, 'E-2', 'Test Two', 'Works', 250000, '9900000002', 'Unlisted Bank', null)",
        (upload_id, upload_id),
    )


# --- Shape: what the backend reads and writes exists ---------------------------------------------


def test_migrations_apply_in_order(db):
    assert [p.name[:4] for p in MIGRATIONS] == ["0001", "0002", "0003", "0004", "0005", "0006", "0007"]


def test_every_function_has_a_fixed_search_path(db):
    """Supabase lint 0011 (PRO-20, NFR-002): no function in public resolves names via the caller's path."""
    rows = db.execute(
        "select p.proname, p.proconfig from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname = 'public'"
    ).fetchall()
    assert {name for name, _ in rows} >= {
        "set_updated_at",
        "audit_log_append_only",
        "claim_upload",
        "write_analysis_results",
        "review_employee",
    }
    for name, config in rows:
        assert "search_path=public, pg_temp" in (config or []), name


def test_search_path_migration_runs_twice(db):
    (path,) = [p for p in MIGRATIONS if p.name.startswith("0006")]
    run_sql(db, path.read_text())


def test_repository_columns_exist(db):
    employees = columns(db, "employees")
    for name in sr.EMPLOYEE_COLUMNS.split(",") + sr.RECORD_COLUMNS.split(","):
        assert name in employees, name
    assert "ministry" not in employees and employees["bank_code"] is True  # nullable (FR-003)

    uploads = columns(db, "uploads")
    assert {"pay_period", "source_columns", "lease_expires_at", "attempts"} <= set(uploads)
    assert uploads["pay_period"] is False

    results = columns(db, "analysis_results")
    for name in (*sr.SUMMARY_FIELDS, "upload_id", "analysis_duration_seconds", "processed_at"):
        assert name in results, name
    assert "estimated_loss" not in results and "ministry_breakdown" not in results

    assert set(columns(db, "banks")) >= {"code", "name", "active", "aliases"}
    assert set(columns(db, "audit_log")) >= {"actor_id", "action", "target_type", "target_id", "before", "after"}


def test_pay_period_must_be_a_month_start(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        new_upload(db, pay_period="2026-11-15")


def test_bank_codes_are_normalised(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("insert into public.banks (code, name) values ('test-lower', 'Example Bank')")
    db.execute("insert into public.banks (code, name, aliases) values ('TEST-001', 'Example Bank', '{Example}')")
    row = db.execute("select active, aliases from public.banks where code = 'TEST-001'").fetchone()
    assert row == (True, ["Example"])


# --- Functions the job runner calls (FR-004, DEC-006) -------------------------------------------


def test_claim_and_write_results_as_service_role(db):
    upload_id = new_upload(db)
    add_employees(db, upload_id)
    rows = [
        {
            "row_number": 1,
            "fraud_score": 60,
            "classification": "HIGH_RISK",
            "red_flags": [{"rule": "SHARED_ACCOUNT", "evidence": "Account ******0001 linked to 5 employees"}],
            "rules": ["SHARED_ACCOUNT"],
        },
        {"row_number": 2, "fraud_score": 0, "classification": "VERIFIED", "red_flags": [], "rules": []},
    ]
    db.execute("set role service_role")
    try:
        claimed = db.execute("select status, attempts from public.claim_upload(%s, 300, 3)", (upload_id,)).fetchall()
        assert claimed == [("processing", 1)]
        assert db.execute("select * from public.claim_upload(%s, 300, 3)", (upload_id,)).fetchall() == []
        for _ in range(2):  # a re-run writes the same values
            count = db.execute(
                "select public.write_analysis_results(%s, %s::jsonb)", (upload_id, json.dumps(rows))
            ).fetchone()[0]
            assert count == 2
        stored = db.execute(
            "select row_number, fraud_score, classification, rules, red_flags from public.employees "
            "where upload_id = %s order by row_number",
            (upload_id,),
        ).fetchall()
        assert [(r[0], float(r[1]), r[2], r[3]) for r in stored] == [
            (1, 60.0, "HIGH_RISK", ["SHARED_ACCOUNT"]),
            (2, 0.0, "VERIFIED", []),
        ]
        assert stored[0][4][0]["rule"] == "SHARED_ACCOUNT"
        summary = {
            "upload_id": upload_id,
            "total_employees": 2,
            "flagged_count": 1,
            "estimated_annual_exposure": json.dumps({"high_risk": 3000000.0, "review_required": 0.0}),
            "classification_counts": json.dumps({"HIGH_RISK": 1, "REVIEW_REQUIRED": 0, "VERIFIED": 1}),
            "rules_skipped": ["DR-001"],
            "rule_config": json.dumps({"weights": {"DR-004": 50}}),
            "as_of": "2026-11-30",
        }
        for _ in range(2):  # upsert on upload_id
            db.execute(
                "insert into public.analysis_results (upload_id, total_employees, flagged_count, "
                "estimated_annual_exposure, classification_counts, rules_skipped, rule_config, as_of) "
                "values (%(upload_id)s, %(total_employees)s, %(flagged_count)s, %(estimated_annual_exposure)s, "
                "%(classification_counts)s, %(rules_skipped)s, %(rule_config)s, %(as_of)s) "
                "on conflict (upload_id) do update set flagged_count = excluded.flagged_count",
                summary,
            )
        assert db.execute(
            "select count(*) from public.analysis_results where upload_id = %s", (upload_id,)
        ).fetchone() == (1,)
    finally:
        db.execute("reset role")


def test_exposure_must_have_both_classes(db):
    upload_id = new_upload(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "insert into public.analysis_results (upload_id, total_employees, flagged_count, "
            "estimated_annual_exposure) values (%s, 0, 0, '{\"high_risk\": 0}')",
            (upload_id,),
        )


def test_review_is_conditional_and_audited_in_one_transaction(db):
    upload_id = new_upload(db)
    add_employees(db, upload_id)
    employee_id = db.execute(
        "select id from public.employees where upload_id = %s and row_number = 1", (upload_id,)
    ).fetchone()[0]
    reviewer = db.execute("insert into auth.users (id) values (gen_random_uuid()) returning id").fetchone()[0]
    before = json.dumps({"review_status": "OPEN", "review_reason": None, "review_note": None})
    after = json.dumps({"review_status": "CLEARED", "review_reason": "VERIFIED_IN_PERSON", "review_note": "Verified"})
    call = (
        "select public.review_employee(%s, %s, 'CLEARED', 'VERIFIED_IN_PERSON', 'Verified in person', %s, now(),"
        " %s::jsonb, %s::jsonb)"
    )
    audit_rows = "select count(*) from public.audit_log where target_type = 'employee' and target_id = %s"

    db.execute("set role service_role")
    try:
        assert db.execute(call, (employee_id, "OPEN", reviewer, before, after)).fetchone()[0] is True
        # a stale expected status changes nothing and writes no audit row
        assert db.execute(call, (employee_id, "OPEN", reviewer, before, after)).fetchone()[0] is False
        stored = db.execute(
            "select review_status, review_reason, review_note, reviewed_by from public.employees where id = %s",
            (employee_id,),
        ).fetchone()
        assert stored == ("CLEARED", "VERIFIED_IN_PERSON", "Verified in person", reviewer)
        assert db.execute(audit_rows, (str(employee_id),)).fetchone()[0] == 1
        row = db.execute(
            "select action, actor_id, before, after from public.audit_log where target_id = %s", (str(employee_id),)
        ).fetchone()
        assert row == ("employee.reviewed", reviewer, json.loads(before), json.loads(after))
        # an invalid status is rejected by the column check, and the audit insert rolls back with it
        with pytest.raises(psycopg.errors.CheckViolation):
            db.execute(
                "select public.review_employee(%s, 'CLEARED', 'MAYBE', null, 'x', %s, now(), null, null)",
                (employee_id, reviewer),
            )
        # a reason that does not fit the status is rejected (PRO-53), and so is a reason on a reopen
        for status, reason in (("CONFIRMED_GHOST", "VERIFIED_IN_PERSON"), ("CONFIRMED_GHOST", None), ("OPEN", "X")):
            with pytest.raises(psycopg.errors.CheckViolation):
                db.execute(
                    "select public.review_employee(%s, 'CLEARED', %s, %s, 'x', %s, now(), null, null)",
                    (employee_id, status, reason, reviewer),
                )
    finally:
        db.execute("reset role")
    assert db.execute(audit_rows, (str(employee_id),)).fetchone()[0] == 1


# --- Lockdown (NFR-001, NFR-005) -------------------------------------------------------------------


@pytest.mark.parametrize("role", ["anon", "authenticated"])
@pytest.mark.parametrize(
    "statement",
    [
        "select * from public.uploads",
        "select * from public.employees",
        "select * from public.analysis_results",
        "select * from public.banks",
        "select * from public.audit_log",
        "select * from public.user_roles",
        "select public.write_analysis_results(gen_random_uuid(), '[]'::jsonb)",
        "select * from public.claim_upload(gen_random_uuid(), 1, 1)",
        "select public.review_employee(gen_random_uuid(), 'OPEN', 'CLEARED', 'x', 'x', null, now(), null, null)",
    ],
)
def test_browser_roles_can_read_or_run_nothing(db, role, statement):
    db.execute(f"set role {role}")
    try:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute(statement)
    finally:
        db.execute("reset role")


def test_audit_log_is_append_only_for_the_service_role(db):
    db.execute("set role service_role")
    try:
        db.execute(
            "insert into public.audit_log (action, target_type, target_id, after) "
            "values ('upload.created', 'upload', 'u-1', '{\"total_rows\": 2}')"
        )
        for statement in ("update public.audit_log set action = 'x'", "delete from public.audit_log"):
            with pytest.raises(psycopg.Error):
                db.execute(statement)
    finally:
        db.execute("reset role")


@pytest.fixture(scope="module")
def db_without_default_grants():
    """All migrations on a project that grants its API roles no table rights by default."""
    for url in fresh_database(SUPABASE_STUB_NO_TABLE_GRANTS):
        with psycopg.connect(url, autocommit=True) as conn:
            for path in MIGRATIONS:
                run_sql(conn, path.read_text())
            yield conn


def test_table_rights_do_not_depend_on_supabase_defaults(db_without_default_grants):
    """0007 (PRO-20): the backend gets exactly what it needs, the browser roles nothing."""
    conn = db_without_default_grants
    rows = conn.execute(
        "select r.role, c.relname, array_agg(p.priv order by p.priv) "
        "from (values ('anon'), ('authenticated'), ('service_role')) r(role) "
        "cross join pg_class c "
        "cross join (values ('select'), ('insert'), ('update'), ('delete'), ('truncate')) p(priv) "
        "where c.relnamespace = 'public'::regnamespace and c.relkind = 'r' "
        "and has_table_privilege(r.role, c.oid, p.priv) group by 1, 2"
    ).fetchall()
    full = ["delete", "insert", "select", "update"]
    tables = ("user_roles", "uploads", "employees", "analysis_results", "payout_previews", "payouts", "banks")
    expected = {("service_role", t): full for t in tables} | {("service_role", "audit_log"): ["insert", "select"]}
    assert {(role, table): rights for role, table, rights in rows} == expected


def test_backend_works_without_supabase_default_grants(db_without_default_grants):
    conn = db_without_default_grants
    conn.execute("set role service_role")
    try:
        upload_id = new_upload(conn)
        add_employees(conn, upload_id)
        assert conn.execute("select status from public.claim_upload(%s, 300, 3)", (upload_id,)).fetchall() == [
            ("processing",)
        ]
        rows = [{"row_number": 1, "fraud_score": 0, "classification": "VERIFIED", "red_flags": [], "rules": []}]
        query = "select public.write_analysis_results(%s, %s::jsonb)"
        assert conn.execute(query, (upload_id, json.dumps(rows))).fetchone() == (1,)
        conn.execute("insert into public.audit_log (action, target_type) values ('upload.created', 'upload')")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("delete from public.audit_log")
        conn.execute("delete from public.uploads where id = %s", (upload_id,))
    finally:
        conn.execute("reset role")


def test_table_grants_migration_runs_twice(db):
    (path,) = [p for p in MIGRATIONS if p.name.startswith("0007")]
    run_sql(db, path.read_text())


# --- Upgrade path: 0001 data survives 0002 and 0003 ----------------------------------------------


def test_upgrade_keeps_existing_rows():
    name = f"gotcha_upgrade_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'create database "{name}"')
    url = psycopg.conninfo.make_conninfo(DATABASE_URL, dbname=name)
    try:
        with psycopg.connect(url, autocommit=True) as conn:
            run_sql(conn, SUPABASE_STUB)
            run_sql(conn, MIGRATIONS[0].read_text())
            upload_id = str(
                conn.execute(
                    "insert into public.uploads (filename, total_rows, created_at) "
                    "values ('old.csv', 1, '2026-10-17T09:00:00Z') returning id"
                ).fetchone()[0]
            )
            conn.execute(
                "insert into public.employees (upload_id, row_number, name, ministry, salary, bank_account, "
                "bank_code) values (%s, 1, 'Test One', 'Works', 250000, '9900000001', 'TEST-001')",
                (upload_id,),
            )
            conn.execute(
                "insert into public.analysis_results (upload_id, total_employees, flagged_count, estimated_loss, "
                'ministry_breakdown) values (%s, 1, 1, 3000000, \'[{"ministry": "Works"}]\')',
                (upload_id,),
            )
            for path in MIGRATIONS[1:]:
                run_sql(conn, path.read_text())
            assert conn.execute("select pay_period::text from public.uploads").fetchone() == ("2026-10-01",)
            assert conn.execute("select department from public.employees").fetchone() == ("Works",)
            exposure, breakdown = conn.execute(
                "select estimated_annual_exposure, department_breakdown from public.analysis_results"
            ).fetchone()
            assert exposure == {"high_risk": 3000000, "review_required": 0}
            assert breakdown == [{"ministry": "Works"}]  # contents kept as stored
    finally:
        with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
            admin.execute(f'drop database if exists "{name}" with (force)')


# --- Bank list seed (DATA-009, DEC-026) ----------------------------------------------------------


def test_bank_seed_loads_twice_and_resolves_payroll_spellings(db):
    seed = (MIGRATIONS[0].parent.parent / "seed" / "banks.sql").read_text()
    with db.transaction(force_rollback=True):
        db.execute("delete from public.banks")
        run_sql(db, seed)
        run_sql(db, seed)
        rows = db.execute("select code, name, active, aliases from public.banks").fetchall()

    banks = [Bank(code, name, active, tuple(aliases)) for code, name, active, aliases in rows]
    assert len(banks) == 32
    # No spelling may point at two banks.
    keys = [key for b in banks for key in {_bank_key(n) for n in (b.name, *b.aliases)}]
    assert len(keys) == len(set(keys))

    directory = BankDirectory(banks)
    for spelling, code in {
        "GTBank": "058",
        "Guaranty Trust Bank Plc": "058",
        "First Bank Nigeria Limited": "011",
        "United Bank For Africa Plc": "033",
        "FCMB": "214",
        "Union Bank of Nigeria Plc": "032",
        "Unity  Bank Plc": "215",
        "Access": "044",
        "Sterling": "232",
        "Premium Trust Bank": "105",
    }.items():
        assert directory.resolve(None, spelling) is directory.resolve(code, None) is not None, spelling
