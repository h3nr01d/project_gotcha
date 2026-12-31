"""The deployment check script against a real Postgres (PRO-47, PRO-20; NFR-001, NFR-005, FR-043).

`supabase/checks/verify_deploy.sql` is what an operator runs in Supabase's SQL
Editor after the migrations. These tests run it on a throwaway database with the
same Supabase stub as test_migrations.py and make sure it passes a correct setup
and catches each way a setup can go wrong.

Skipped unless GOTCHA_TEST_DATABASE_URL is set. Synthetic data only.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import pytest

from tests.test_migrations import DATABASE_URL, MIGRATIONS, SUPABASE_STUB, SUPABASE_STUB_NO_TABLE_GRANTS, run_sql

pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="GOTCHA_TEST_DATABASE_URL not set")

psycopg = pytest.importorskip("psycopg") if DATABASE_URL else None

CHECK_SQL = (Path(__file__).resolve().parents[2] / "supabase" / "checks" / "verify_deploy.sql").read_text()

CHECK_NAMES = [
    "tables exist",
    "migration 0003 columns exist",
    "backend functions exist",
    "backend can run its functions",
    "browser cannot run backend functions",
    "browser cannot read or write any table",
    "row-level security on, no policies",
    "audit log is append-only",
    "bank list filled",
    "first admin exists",
    "functions have a fixed search_path",
    "backend can read and write its tables",
]


def make_database(migrations, stub=SUPABASE_STUB):
    name = f"gotcha_check_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'create database "{name}"')
    url = psycopg.conninfo.make_conninfo(DATABASE_URL, dbname=name)
    with psycopg.connect(url, autocommit=True) as conn:
        run_sql(conn, stub)
        for path in migrations:
            run_sql(conn, path.read_text())
    return name, url


@pytest.fixture
def connect():
    """Returns a function that builds a fresh database with the given migrations."""
    names = []
    conns = []

    def _connect(migrations=MIGRATIONS, stub=SUPABASE_STUB):
        name, url = make_database(migrations, stub)
        names.append(name)
        conn = psycopg.connect(url, autocommit=True)
        conns.append(conn)
        return conn

    yield _connect
    for conn in conns:
        conn.close()
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        for name in names:
            admin.execute(f'drop database if exists "{name}" with (force)')


def xml_supported() -> bool:
    """The script counts rows with query_to_xml, so a missing table cannot break it.

    Supabase and the CI image (postgres:16) are built with XML support; some local builds are not.
    """
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        try:
            conn.execute("select query_to_xml('select 1 as n', false, false, '')")
        except psycopg.errors.FeatureNotSupported:
            return False
    return True


@pytest.fixture(scope="module", autouse=True)
def needs_xml():
    if not xml_supported():
        pytest.skip("this Postgres build has no XML support; CI and Supabase do")


def run_check(conn) -> dict:
    """Runs the script in a read-only transaction, as the Supabase SQL Editor's owner would."""
    with conn.transaction():
        conn.execute("set transaction read only")
        rows = conn.execute(CHECK_SQL).fetchall()
    assert [r[0] for r in rows] == CHECK_NAMES
    return {name: {"ok": ok, "detail": detail, "fix": fix} for name, ok, detail, fix in rows}


def finish_setup(conn) -> None:
    """The two manual steps in DEPLOY.md: fill the bank list (1.2) and make the first admin (4.2)."""
    user_id = str(uuid.uuid4())
    conn.execute("insert into auth.users (id) values (%s)", (user_id,))
    conn.execute("insert into public.user_roles (user_id, role) values (%s, 'admin')", (user_id,))
    conn.execute("insert into public.banks (code, name) values ('TEST-001', 'Example Bank')")


def review_function(conn) -> str:
    """review_employee's current signature: 0005 (PRO-53) replaced 0004's with one more argument."""
    rows = conn.execute("select oid::regprocedure::text from pg_proc where proname = 'review_employee'").fetchall()
    assert len(rows) == 1, rows
    return rows[0][0]


def failing(result: dict) -> set:
    return {name for name, row in result.items() if not row["ok"]}


def test_fresh_migrations_pass_except_the_two_manual_steps(connect):
    conn = connect()
    result = run_check(conn)
    assert failing(result) == {"bank list filled", "first admin exists"}
    assert result["bank list filled"]["detail"] == "0 active banks"
    assert "DEPLOY.md 1.2" in result["bank list filled"]["fix"]
    assert "DEPLOY.md 4.2" in result["first admin exists"]["fix"]


def test_complete_setup_passes_every_check(connect):
    conn = connect()
    finish_setup(conn)
    result = run_check(conn)
    assert failing(result) == set()
    assert result["tables exist"]["detail"] == "all 8 present"


def test_only_inactive_banks_do_not_count(connect):
    conn = connect()
    finish_setup(conn)
    conn.execute("update public.banks set active = false")
    assert failing(run_check(conn)) == {"bank list filled"}


def test_missing_migrations_are_named_without_the_script_failing(connect):
    conn = connect(MIGRATIONS[:1])  # 0001 only
    result = run_check(conn)
    assert "banks" in result["tables exist"]["detail"]
    assert "employees.department" in result["migration 0003 columns exist"]["detail"]
    detail = result["backend functions exist"]["detail"]
    assert "(0002)" in detail and "(0004)" in detail and "(0001)" not in detail
    assert {"tables exist", "migration 0003 columns exist", "backend functions exist", "bank list filled"} <= failing(
        result
    )
    # The lockdown from 0001 already holds.
    assert not {"browser cannot read or write any table", "row-level security on, no policies"} & failing(result)


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_a_table_opened_to_the_browser_fails(connect, role):
    conn = connect()
    finish_setup(conn)
    conn.execute(f"grant select on public.employees to {role}")
    result = run_check(conn)
    assert failing(result) == {"browser cannot read or write any table"}
    assert f"{role} -> employees" in result["browser cannot read or write any table"]["detail"]
    assert result["browser cannot read or write any table"]["fix"].startswith("Do not deploy")


def test_a_new_table_with_default_grants_fails(connect):
    """Supabase grants new tables to the browser by default; the check covers tables it does not know."""
    conn = connect()
    finish_setup(conn)
    conn.execute("create table public.extra (id int)")
    result = run_check(conn)
    assert failing(result) == {"browser cannot read or write any table", "row-level security on, no policies"}
    assert "anon -> extra" in result["browser cannot read or write any table"]["detail"]
    assert "RLS off: extra" in result["row-level security on, no policies"]["detail"]


def test_a_function_opened_to_the_browser_fails(connect):
    conn = connect()
    finish_setup(conn)
    conn.execute(f"grant execute on function public.{review_function(conn)} to authenticated")
    result = run_check(conn)
    assert failing(result) == {"browser cannot run backend functions"}
    assert "authenticated -> review_employee(" in result["browser cannot run backend functions"]["detail"]


# A later migration's replacement: different arguments from any version shipped so far.
REPLACEMENT = "review_employee(p_id uuid, p_extra text, p_note text, p_by uuid, p_at timestamptz, p_after jsonb)"
REPLACEMENT_SIG = "review_employee(uuid, text, text, uuid, timestamptz, jsonb)"


def test_a_function_replaced_with_a_new_signature_is_still_checked(connect):
    """A later migration (0005) replaces review_employee with more arguments: still found, still checked."""
    conn = connect()
    finish_setup(conn)
    conn.execute(f"drop function public.{review_function(conn)}")
    # Supabase's default grants open the new function to the browser.
    conn.execute(
        f"create function public.{REPLACEMENT} returns void language sql "
        "set search_path = public, pg_temp as $$ select $$"
    )
    result = run_check(conn)
    assert failing(result) == {"browser cannot run backend functions"}
    detail = result["browser cannot run backend functions"]["detail"]
    assert "anon -> review_employee(uuid,text,text,uuid,timestamp with time zone,jsonb)" in detail

    conn.execute(f"revoke execute on function public.{REPLACEMENT_SIG} from public, anon, authenticated")
    assert failing(run_check(conn)) == set()


def test_a_function_the_backend_cannot_run_fails(connect):
    conn = connect()
    finish_setup(conn)
    conn.execute("revoke execute on function public.write_analysis_results(uuid, jsonb) from service_role")
    assert failing(run_check(conn)) == {"backend can run its functions"}


def test_a_function_without_a_fixed_search_path_fails(connect):
    """Before 0006, and for any function added later without `set search_path`."""
    conn = connect([p for p in MIGRATIONS if p.name < "0006"])
    finish_setup(conn)
    result = run_check(conn)
    assert failing(result) == {"functions have a fixed search_path"}
    detail = result["functions have a fixed search_path"]["detail"]
    for name in ("audit_log_append_only()", "claim_upload(", "set_updated_at()", "write_analysis_results("):
        assert name in detail, name
    assert "review_employee" not in detail  # 0005 already sets it
    assert "0006" in result["functions have a fixed search_path"]["fix"]


def test_tables_the_backend_cannot_use_fail(connect):
    """A project without Supabase's old default table grants, before 0007 and after it."""
    conn = connect([p for p in MIGRATIONS if p.name < "0007"], stub=SUPABASE_STUB_NO_TABLE_GRANTS)
    finish_setup(conn)
    result = run_check(conn)
    assert failing(result) == {"backend can read and write its tables"}
    row = result["backend can read and write its tables"]
    assert "audit_log (insert/select)" in row["detail"]
    assert "uploads (delete/insert/select/update)" in row["detail"]
    assert "0007" in row["fix"]

    for path in (p for p in MIGRATIONS if p.name >= "0007"):
        run_sql(conn, path.read_text())
    assert failing(run_check(conn)) == set()


def test_one_missing_table_right_is_named(connect):
    conn = connect()
    finish_setup(conn)
    conn.execute("revoke delete on public.uploads from service_role")
    result = run_check(conn)
    assert failing(result) == {"backend can read and write its tables"}
    assert result["backend can read and write its tables"]["detail"] == "not granted: uploads (delete)"


def test_a_policy_fails(connect):
    conn = connect()
    finish_setup(conn)
    conn.execute("create policy open_read on public.uploads for select using (true)")
    result = run_check(conn)
    assert failing(result) == {"row-level security on, no policies"}
    assert "uploads.open_read" in result["row-level security on, no policies"]["detail"]


def test_rls_switched_off_fails(connect):
    conn = connect()
    finish_setup(conn)
    conn.execute("alter table public.audit_log disable row level security")
    result = run_check(conn)
    assert failing(result) == {"row-level security on, no policies"}
    assert "RLS off: audit_log" in result["row-level security on, no policies"]["detail"]


@pytest.mark.parametrize(
    "statement",
    [
        "grant delete on public.audit_log to service_role",
        "drop trigger audit_log_no_update on public.audit_log",
    ],
)
def test_an_editable_audit_log_fails(connect, statement):
    conn = connect()
    finish_setup(conn)
    conn.execute(statement)
    assert failing(run_check(conn)) == {"audit log is append-only"}


def test_the_script_changes_nothing():
    """It must be safe to rerun: no statement that writes or changes structure."""
    body = "\n".join(line.split("--", 1)[0] for line in CHECK_SQL.splitlines()).lower()
    body = re.sub(r"'[^']*'", "''", body)  # text shown to the operator may say "delete"
    for word in ("insert ", "update ", "delete ", "drop ", "alter ", "create ", "grant ", "revoke ", "truncate "):
        assert word not in body, word
