"""scripts/e2e_check.py against the app in memory (PRO-48; test_plan.md §6, NFR-003, DEC-027).

The script is written for the deployed stack. These tests run it through the
FastAPI test client instead of HTTPS, with the test users' ids as tokens, so it
is known to pass against a correct backend before it meets a deployed one, and
to fail when the backend leaks an account number or is not in mock mode.

Synthetic data only (`sample_data/payroll_100.csv`).
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api import common
from app.db.repository import InMemoryRepository
from app.deps import current_user, limiter
from tests import test_api as api_t

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "e2e_check.py"
_spec = importlib.util.spec_from_file_location("e2e_check", SCRIPT)
e2e = importlib.util.module_from_spec(_spec)
sys.modules["e2e_check"] = e2e  # dataclasses look the module up while it loads
_spec.loader.exec_module(e2e)

SAMPLE = e2e.load_sample(e2e.DEFAULT_SAMPLE)
PAY_PERIOD = "2026-11-01"
AUDITOR, APPROVER = "auditor-1", "approver-1"


class ClientApi:
    """The script's HTTP interface over the test client; a token is a test user id."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    def send(self, method, path, token=None, json_body=None, multipart=None):
        headers = api_t.as_(token)
        if multipart is not None:
            fields, (part, filename, content, ctype) = multipart
            r = self.client.request(
                method, path, headers=headers, data=fields, files={part: (filename, content, ctype)}
            )
        else:
            r = self.client.request(method, path, headers=headers, json=json_body)
        return e2e.Reply(r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content)


class _Table:
    def select(self, *_):
        return self

    def limit(self, *_):
        return self

    def execute(self):
        return None


class _Supabase:
    def table(self, _):
        return _Table()


@pytest.fixture
def repo():
    return InMemoryRepository(clock=api_t.Clock(), banks=api_t.BANKS)


@pytest.fixture
def api(repo, monkeypatch):
    monkeypatch.setattr("app.db.client.get_supabase", lambda: _Supabase())  # /api/health's ping
    main.app.dependency_overrides[common.get_repository] = lambda: repo
    main.app.dependency_overrides[current_user] = api_t.fake_user
    limiter.reset()
    yield ClientApi(TestClient(main.app, raise_server_exceptions=False))
    main.app.dependency_overrides.clear()
    limiter.reset()


def run(api, auditor=AUDITOR, approver=APPROVER):
    lines = []
    report = e2e.Report(out=lines.append)
    upload = e2e.run(api, auditor, approver, SAMPLE, PAY_PERIOD, report, sleep=lambda _: None)
    return report, upload, "\n".join(lines)


def test_the_sample_is_read_for_the_privacy_checks():
    assert SAMPLE.rows == 100
    assert len(SAMPLE.accounts) > 50 and all(len(a) >= 10 for a in SAMPLE.accounts)
    assert len(SAMPLE.names) > 50


def test_every_check_passes_against_a_correct_backend(api, repo):
    report, upload, output = run(api)
    assert report.failed == [], output
    assert report.skipped == []
    assert len(report.passed) >= 40
    for step in ("§6.1", "§6.2", "§6.4", "§6.5", "§6.6", "§6.7", "§6.8", "§6.9"):
        assert any(line.startswith(step) for line in report.passed), step
    assert repo.get_upload(upload["id"]).status == "completed"


def test_the_run_writes_the_audit_rows_it_tells_the_operator_to_expect(api, repo):
    _, upload, output = run(api)
    actions = sorted(e.action for e in repo.audit_log)
    assert actions.count("upload.created") == 1
    assert actions.count("employee.reviewed") == 4  # three by A, one by B; refused calls add none
    assert actions.count("payee_list.exported") == 1
    assert "employee.reviewed 4, payee_list.exported 1, upload.created 1" in output
    assert f"delete from public.uploads where id = '{upload['id']}'" in output


def test_one_user_with_both_roles_skips_only_the_dec_027_check(api, monkeypatch):
    monkeypatch.setitem(api_t.ROLES, "both-1", {"auditor", "approver"})
    report, _, output = run(api, auditor="both-1", approver="both-1")
    assert report.failed == [], output
    assert [line.split(" (")[0] for line in report.skipped] == ["§6.7 A cannot resolve an escalated case"]


def test_output_carries_no_names_accounts_or_tokens(api):
    _, _, output = run(api)
    lowered = output.casefold()
    assert not [a for a in SAMPLE.accounts if a in output]
    assert not [n for n in SAMPLE.names if n in lowered]
    assert AUDITOR not in output and APPROVER not in output


def test_it_stops_before_uploading_when_the_api_is_not_in_mock_mode(api, repo, monkeypatch):
    monkeypatch.setattr(main.settings, "mock_squad", False)
    report, upload, output = run(api)
    assert upload is None
    assert any("mock mode" in line for line in report.failed), output
    assert repo.list_uploads(10, 0)[1] == 0


@pytest.mark.parametrize(
    "auditor, approver, missing",
    [
        ("nobody-1", APPROVER, "user A holds the auditor role"),
        (AUDITOR, AUDITOR, "user B holds the approver role"),
        ("not-a-user", APPROVER, "user A's token is accepted"),
    ],
)
def test_it_stops_before_uploading_without_the_right_roles(api, repo, auditor, approver, missing):
    report, upload, output = run(api, auditor=auditor, approver=approver)
    assert upload is None
    assert any(missing in line for line in report.failed), output
    assert repo.list_uploads(10, 0)[1] == 0


class LeakyApi(ClientApi):
    """A broken backend: the network graph carries one full account number from the file."""

    def send(self, method, path, token=None, json_body=None, multipart=None):
        reply = super().send(method, path, token, json_body, multipart)
        if path.endswith("/network"):
            reply.body = reply.body.replace(b'"upload_id"', f'"leak":"{SAMPLE.accounts[0]}","upload_id"'.encode(), 1)
        return reply


def test_a_leaked_account_number_fails_the_run_without_being_printed(api):
    report, _, output = run(LeakyApi(api.client))
    leaks = [line for line in report.failed if line.startswith("§6.5 no response carries a full account number")]
    assert leaks and "/network" in leaks[0], output
    assert SAMPLE.accounts[0] not in output
    assert e2e._mask(SAMPLE.accounts[0]) in output


class NamesInNetwork(ClientApi):
    def send(self, method, path, token=None, json_body=None, multipart=None):
        reply = super().send(method, path, token, json_body, multipart)
        if path.endswith("/network"):
            reply.body = reply.body.replace(b'"upload_id"', f'"who":"{SAMPLE.names[0]}","upload_id"'.encode(), 1)
        return reply


def test_a_name_outside_the_case_pages_fails_the_run(api):
    report, _, output = run(NamesInNetwork(api.client))
    assert any(line.startswith("§6.5 names appear only") for line in report.failed), output


def test_only_sample_files_are_uploaded(tmp_path):
    other = tmp_path / "payroll.csv"
    other.write_bytes((ROOT / "sample_data" / "payroll_100.csv").read_bytes())
    with pytest.raises(e2e.Stop, match="sample_data"):
        e2e.load_sample(other)


def test_tokens_come_from_the_environment_without_a_bearer_prefix(monkeypatch):
    monkeypatch.setenv(e2e.AUDITOR_ENV, "Bearer abc.def.ghi")
    assert e2e.read_token(e2e.AUDITOR_ENV, "", ask=lambda _: pytest.fail("prompted")) == "abc.def.ghi"


def test_main_refuses_a_bad_pay_period_and_a_missing_token(monkeypatch, capsys):
    monkeypatch.delenv(e2e.AUDITOR_ENV, raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert e2e.main(["https://api.example.org", "--pay-period", "2026-11-15"]) == 2
    assert e2e.main(["https://api.example.org"]) == 2
    assert e2e.AUDITOR_ENV in capsys.readouterr().out


def test_multipart_body_carries_the_file_and_the_pay_period():
    body, ctype = e2e._encode_multipart({"pay_period": PAY_PERIOD}, ("file", "a.csv", b"x,y\r\n1,2\r\n", "text/csv"))
    boundary = ctype.split("boundary=")[1]
    assert body.startswith(f"--{boundary}\r\n".encode()) and body.endswith(f"--{boundary}--\r\n".encode())
    assert b'name="pay_period"\r\n\r\n2026-11-01\r\n' in body
    assert b'name="file"; filename="a.csv"\r\nContent-Type: text/csv\r\n\r\nx,y\r\n1,2\r\n' in body


@pytest.mark.parametrize(
    "text, found",
    [
        ('{"high_risk": 1234568000.0}', []),  # a ₦1bn+ exposure is not an account
        ('{"leak": "1234568000"}', ["1234568000"]),
        ("paid into 1234568000.", ["1234568000"]),
        ("******8000", []),
    ],
)
def test_the_generic_number_check_skips_decimals_only(text, found):
    assert e2e._LONG_NUMBER.findall(text) == found
