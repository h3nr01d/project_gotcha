"""Job runner and in-memory repository (PRO-30, FR-004, FR-005, FR-022, NFR-007, NFR-008).

Synthetic data only. A fake clock drives leases, so no test sleeps.
"""

from __future__ import annotations

import logging
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.db.repository import UTC, EmployeeQuery, InMemoryRepository
from app.domain.detection import analyze
from app.domain.parsing import Bank, BankDirectory, parse_payroll
from app.services.jobs import JobRunner, as_of_for
from tests.privacy import assert_no_unmasked_accounts

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import make_sample  # noqa: E402

PAY_PERIOD = date(2026, 11, 1)
LEASE = 300
MAX_ATTEMPTS = 3


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def sample_rows():
    banks = BankDirectory(Bank(code, name) for name, code in make_sample.BANKS)
    parsed = parse_payroll((ROOT / "sample_data" / "payroll_100.csv").read_bytes(), as_of_for(PAY_PERIOD), banks)
    return parsed


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def repo(clock):
    return InMemoryRepository(clock=clock)


@pytest.fixture
def parsed():
    return sample_rows()


def new_upload(repo, parsed, columns=None):
    return repo.create_upload("payroll.csv", PAY_PERIOD, parsed.rows, columns or parsed.columns, created_by="user-1")


def runner(repo, **kwargs):
    kwargs.setdefault("chunk_size", 30)
    return JobRunner(repo, lease_seconds=LEASE, max_attempts=MAX_ATTEMPTS, **kwargs)


def all_employees(repo, upload_id):
    return repo.list_employees(upload_id, EmployeeQuery(limit=500)).items


def state(repo, upload_id):
    """Everything a re-run must reproduce: per-row analysis and the summary data."""
    rows = [
        (e.row.row_number, e.fraud_score, e.classification, e.red_flags, e.rules)
        for e in all_employees(repo, upload_id)
    ]
    return rows, repo.get_summary(upload_id).data


# --- Happy path -----------------------------------------------------------------------------


def test_upload_is_stored_queued_with_its_rows(repo, parsed):
    upload = new_upload(repo, parsed)
    assert (upload.status, upload.attempts, upload.total_rows, upload.pay_period) == ("queued", 0, 100, PAY_PERIOD)
    assert [e.classification for e in all_employees(repo, upload.id)] == [None] * 100


def test_run_stores_detection_results_in_chunks_and_completes(repo, parsed):
    upload = new_upload(repo, parsed)
    assert runner(repo).run_analysis(upload.id) == "completed"

    done = repo.get_upload(upload.id)
    assert (done.status, done.attempts, done.lease_expires_at, done.error) == ("completed", 1, None, None)
    assert done.completed_at is not None

    expected = analyze(parsed.records(), as_of_for(PAY_PERIOD), columns=parsed.columns)
    stored = all_employees(repo, upload.id)
    assert [(e.fraud_score, e.classification, e.rules) for e in stored] == [
        (r.fraud_score, r.classification, r.rules) for r in expected.employees
    ]
    assert repo.get_summary(upload.id).data == expected.summary
    assert repo.write_calls == math.ceil(100 / 30)


def test_as_of_is_the_last_day_of_the_pay_period():
    assert as_of_for(date(2026, 11, 1)) == date(2026, 11, 30)
    assert as_of_for(date(2026, 2, 1)) == date(2026, 2, 28)
    assert as_of_for(date(2028, 2, 1)) == date(2028, 2, 29)


def test_enqueue_hands_the_job_to_the_scheduler(repo, parsed):
    upload = new_upload(repo, parsed)
    scheduled = []
    r = runner(repo)
    r.enqueue(upload.id, lambda func, *args: scheduled.append((func, args)))
    assert repo.get_upload(upload.id).status == "queued"  # nothing ran yet
    func, args = scheduled[0]
    func(*args)
    assert repo.get_upload(upload.id).status == "completed"


def test_missing_columns_reach_detection_as_skipped_rules(repo, parsed):
    columns = parsed.columns - {"biometric_id"}
    upload = new_upload(repo, parsed, columns=columns)
    runner(repo).run_analysis(upload.id)
    assert repo.get_summary(upload.id).data["rules_skipped"] == ["DR-001", "DR-002"]


# --- Claims and leases --------------------------------------------------------------------------


def test_a_running_job_cannot_be_claimed_twice(repo, parsed, clock):
    upload = new_upload(repo, parsed)
    assert repo.claim(upload.id, LEASE, MAX_ATTEMPTS) is not None
    assert runner(repo).run_analysis(upload.id) is None  # lease still valid
    clock.advance(LEASE - 1)
    assert repo.claim(upload.id, LEASE, MAX_ATTEMPTS) is None


def test_finished_jobs_are_not_rerun_by_enqueue(repo, parsed):
    upload = new_upload(repo, parsed)
    r = runner(repo)
    r.enqueue(upload.id)
    r.enqueue(upload.id)
    assert repo.get_upload(upload.id).attempts == 1


def test_expired_lease_is_recovered_and_the_job_finishes(repo, parsed, clock):
    upload = new_upload(repo, parsed)
    repo.claim(upload.id, LEASE, MAX_ATTEMPTS)  # a worker took it, then the host slept
    clock.advance(LEASE + 1)
    assert runner(repo).recover() == [upload.id]
    done = repo.get_upload(upload.id)
    assert (done.status, done.attempts) == ("completed", 2)


def test_recover_runs_queued_jobs_left_by_a_restart(repo, parsed):
    upload = new_upload(repo, parsed)  # stored, but the process stopped before it ran
    assert runner(repo).recover() == [upload.id]
    assert repo.get_upload(upload.id).status == "completed"


def test_recover_fails_jobs_out_of_attempts(repo, parsed, clock):
    a, b = new_upload(repo, parsed), new_upload(repo, parsed)
    for _ in range(MAX_ATTEMPTS):  # a: every attempt's lease ran out
        assert repo.claim(a.id, LEASE, MAX_ATTEMPTS) is not None
        clock.advance(LEASE + 1)
        if _ < MAX_ATTEMPTS - 1:
            repo.recover_expired(MAX_ATTEMPTS)
    repo.claim(b.id, LEASE, MAX_ATTEMPTS)
    repo.release(b.id, "x")
    for _ in range(MAX_ATTEMPTS - 1):  # b: queued, attempts used up
        repo.claim(b.id, LEASE, MAX_ATTEMPTS)
        repo.release(b.id, "x")
    requeued, failed = repo.recover_expired(MAX_ATTEMPTS)
    assert requeued == [] and failed == sorted([a.id, b.id])
    assert repo.get_upload(a.id).error == "Analysis did not finish after retries"
    assert runner(repo).recover() == []


# --- Idempotence (FR-004) -------------------------------------------------------------------------


def test_running_the_same_upload_again_leaves_identical_state(repo, parsed):
    upload = new_upload(repo, parsed)
    r = runner(repo)
    r.run_analysis(upload.id)
    first = state(repo, upload.id)
    repo.release(upload.id, "rerun")  # put it back in the queue
    assert r.run_analysis(upload.id) == "completed"
    assert state(repo, upload.id) == first


def test_a_crash_halfway_through_writing_is_repaired_by_the_retry(repo, parsed, clock):
    upload = new_upload(repo, parsed)
    reference_repo = InMemoryRepository(clock=clock)
    reference = new_upload(reference_repo, parsed)
    runner(reference_repo).run_analysis(reference.id)

    r = runner(repo)
    calls = {"n": 0}
    real_write = repo.write_results

    def flaky_write(upload_id, chunk):
        calls["n"] += 1
        if calls["n"] == 3:
            raise ConnectionError("database went away")
        real_write(upload_id, chunk)

    repo.write_results = flaky_write  # type: ignore[method-assign]
    assert r.run_analysis(upload.id) == "queued"  # attempt 1 failed after two chunks
    assert r.run_analysis(upload.id) == "completed"
    assert state(repo, upload.id) == state(reference_repo, reference.id)


# --- Failures --------------------------------------------------------------------------------------


def test_transient_failure_is_retried_at_once(repo, parsed):
    upload = new_upload(repo, parsed)
    attempts = []

    def flaky(*args, **kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise TimeoutError("blip")
        return analyze(*args, **kwargs)

    assert runner(repo, analyzer=flaky).run_until_settled(upload.id) == "completed"
    assert repo.get_upload(upload.id).attempts == 2


def test_persistent_failure_ends_failed_with_a_generic_error(repo, parsed, caplog):
    upload = new_upload(repo, parsed)
    secret = parsed.rows[0].name

    def broken(*args, **kwargs):
        raise ValueError(f"bad row for {secret} account 9900001234")

    with caplog.at_level(logging.INFO, logger="gotcha.jobs"):
        assert runner(repo, analyzer=broken).run_until_settled(upload.id) == "failed"
    done = repo.get_upload(upload.id)
    assert (done.status, done.attempts, done.lease_expires_at) == ("failed", MAX_ATTEMPTS, None)
    assert done.error.startswith(f"Analysis failed after {MAX_ATTEMPTS} attempts (error_id ")
    assert "ValueError" in caplog.text and "error_id=" in caplog.text
    names = [r.name for r in parsed.rows]
    assert_no_unmasked_accounts([done.error, caplog.text], names=names)
    assert repo.get_summary(upload.id) is None


def test_logs_carry_ids_and_counts_only(repo, parsed, caplog):
    upload = new_upload(repo, parsed)
    with caplog.at_level(logging.INFO, logger="gotcha.jobs"):
        runner(repo).run_analysis(upload.id)
    assert f"job {upload.id}: completed attempt 1, 100 employees" in caplog.text
    assert_no_unmasked_accounts(caplog.text, names=[r.name for r in parsed.rows])


def test_runner_rejects_bad_settings(repo):
    with pytest.raises(ValueError):
        JobRunner(repo, lease_seconds=0, max_attempts=3)


def test_runner_from_settings(repo):
    class S:
        job_lease_seconds, job_max_attempts = 120, 5

    r = JobRunner.from_settings(repo, S())
    assert (r.lease_seconds, r.max_attempts) == (120, 5)


# --- Employee list (FR-022, NFR-008) ---------------------------------------------------------------


@pytest.fixture
def analysed(repo, parsed):
    upload = new_upload(repo, parsed)
    runner(repo).run_analysis(upload.id)
    return upload.id


def page(repo, upload_id, **kwargs):
    kwargs.setdefault("limit", 500)
    return repo.list_employees(upload_id, EmployeeQuery(**kwargs))


def test_filters(repo, analysed):
    flagged = page(repo, analysed, flagged_only=True)
    assert flagged.total > 0 and all(e.classification != "VERIFIED" for e in flagged.items)
    high = page(repo, analysed, classification="HIGH_RISK")
    assert all(e.classification == "HIGH_RISK" for e in high.items)
    shared = page(repo, analysed, rule="SHARED_ACCOUNT")
    assert shared.total > 0 and all("SHARED_ACCOUNT" in e.rules for e in shared.items)
    assert page(repo, analysed, review_status="OPEN").total == 100
    assert page(repo, analysed, review_status="CLEARED").total == 0


def test_sort_and_pagination(repo, analysed):
    by_score = page(repo, analysed, sort_by="fraud_score", sort_order="desc")
    scores = [e.fraud_score for e in by_score.items]
    assert scores == sorted(scores, reverse=True)
    ties = [e.row.row_number for e in by_score.items if e.fraud_score == 0]
    assert ties == sorted(ties)  # stable tie-break on row number
    first, second = page(repo, analysed, limit=40), page(repo, analysed, limit=40, offset=40)
    assert (first.total, len(first.items), first.items[0].row.row_number) == (100, 40, 1)
    assert second.items[0].row.row_number == 41
    assert len(page(repo, analysed, limit=40, offset=80).items) == 20


@pytest.mark.parametrize(
    "kwargs",
    [
        {"limit": 0},
        {"limit": 501},
        {"limit": 10, "offset": -1},
        {"limit": 10, "sort_by": "name"},
        {"limit": 10, "review_status": "DONE"},
    ],
)
def test_query_limits(kwargs):
    with pytest.raises(ValueError):
        EmployeeQuery(**kwargs)


def test_list_uploads_newest_first(repo, parsed, clock):
    a = new_upload(repo, parsed)
    clock.advance(60)
    b = new_upload(repo, parsed)
    items, total = repo.list_uploads(limit=10, offset=0)
    assert total == 2 and [u.id for u in items] == [b.id, a.id]
