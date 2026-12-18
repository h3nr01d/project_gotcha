"""Analysis jobs: claim, analyse, store, recover (PRO-30, DEC-006).

State machine (docs/architecture.md §4):

    queued --claim--> processing --results written--> completed
    processing --lease expired--> queued (recover) --claim--> processing ...
    processing/queued --attempts used up--> failed

Every step is safe to repeat:
- `claim` is atomic (SQL `claim_upload()`), so enqueuing the same upload twice
  runs it once; the second claim gets nothing.
- results overwrite the same columns and the summary is an upsert, so running
  an upload again leaves identical state (FR-004).

So recovery can be generous: on startup, and whenever an upload's status is
read (FR-005), anything that may be stranded is enqueued again.

Privacy: logs and stored errors carry upload ids, counts, exception types and an
error_id only, never row data (NFR-004).
"""

from __future__ import annotations

import calendar
import logging
import time
import uuid
from datetime import date
from typing import Callable, List, Optional, Sequence

from app.db.repository import Repository
from app.domain.detection import AnalysisResult, EmployeeResult, RuleConfig, analyze

logger = logging.getLogger("gotcha.jobs")

# A scheduler such as FastAPI's `BackgroundTasks.add_task`: schedule(func, *args).
Schedule = Callable[..., None]
Analyzer = Callable[..., AnalysisResult]

CHUNK_SIZE = 500


def as_of_for(pay_period: date) -> date:
    """The analysis date for a pay period: its last day. Fixed per upload, so re-runs match (FR-013)."""
    return pay_period.replace(day=calendar.monthrange(pay_period.year, pay_period.month)[1])


def chunked(items: Sequence[EmployeeResult], size: int) -> List[Sequence[EmployeeResult]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


class JobRunner:
    def __init__(
        self,
        repo: Repository,
        *,
        lease_seconds: int,
        max_attempts: int,
        chunk_size: int = CHUNK_SIZE,
        config: Optional[RuleConfig] = None,
        analyzer: Analyzer = analyze,
        timer: Callable[[], float] = time.perf_counter,
    ) -> None:
        if lease_seconds < 1 or max_attempts < 1 or chunk_size < 1:
            raise ValueError("lease_seconds, max_attempts and chunk_size must be positive")
        self.repo = repo
        self.lease_seconds = lease_seconds
        self.max_attempts = max_attempts
        self.chunk_size = chunk_size
        self.config = config or RuleConfig()
        self.analyzer = analyzer
        self.timer = timer

    @classmethod
    def from_settings(cls, repo: Repository, settings) -> JobRunner:
        return cls(repo, lease_seconds=settings.job_lease_seconds, max_attempts=settings.job_max_attempts)

    # --- scheduling ------------------------------------------------------------------------

    def enqueue(self, upload_id: str, schedule: Optional[Schedule] = None) -> None:
        """Run the job in the background via `schedule`, or right away if none is given."""
        if schedule is None:
            self.run_until_settled(upload_id)
        else:
            schedule(self.run_until_settled, upload_id)

    def run_until_settled(self, upload_id: str) -> Optional[str]:
        """Run, retrying at once after a failed attempt while attempts remain."""
        status = self.run_analysis(upload_id)
        while status == "queued":
            status = self.run_analysis(upload_id)
        return status

    # --- one attempt -------------------------------------------------------------------------

    def run_analysis(self, upload_id: str) -> Optional[str]:
        """One attempt. Returns the resulting status, or None if the job could not be claimed."""
        upload = self.repo.claim(upload_id, self.lease_seconds, self.max_attempts)
        if upload is None:
            logger.info("job %s: not claimable (running elsewhere, finished or out of attempts)", upload_id)
            return None
        try:
            records = self.repo.load_records(upload_id)
            start = self.timer()
            result = self.analyzer(records, as_of_for(upload.pay_period), self.config, columns=upload.columns)
            duration = self.timer() - start
            for chunk in chunked(result.employees, self.chunk_size):
                self.repo.write_results(upload_id, chunk)
            self.repo.upsert_summary(upload_id, result.summary, duration)
            self.repo.complete(upload_id)
        except Exception as exc:  # noqa: BLE001 - any failure is recorded, never re-raised into the worker
            error_id = str(uuid.uuid4())
            logger.error(
                "job %s: attempt %d of %d failed with %s [error_id=%s]",
                upload_id,
                upload.attempts,
                self.max_attempts,
                type(exc).__name__,
                error_id,
            )
            if upload.attempts >= self.max_attempts:
                self.repo.fail(upload_id, f"Analysis failed after {upload.attempts} attempts (error_id {error_id})")
                return "failed"
            self.repo.release(upload_id, f"Analysis attempt {upload.attempts} failed (error_id {error_id}); retrying")
            return "queued"
        logger.info(
            "job %s: completed attempt %d, %d employees, %d flagged, %.2fs",
            upload_id,
            upload.attempts,
            result.summary["total_employees"],
            result.summary["flagged_count"],
            duration,
        )
        return "completed"

    # --- recovery ----------------------------------------------------------------------------

    def recover(self, schedule: Optional[Schedule] = None) -> List[str]:
        """Requeue expired leases, fail exhausted jobs, and enqueue everything waiting.

        Call on startup and when an upload's status is read (FR-005). Returns the ids enqueued.
        """
        requeued, failed = self.repo.recover_expired(self.max_attempts)
        waiting = self.repo.queued_ids(self.max_attempts)
        if requeued or failed:
            logger.info("recovery: %d lease(s) expired and requeued, %d job(s) failed", len(requeued), len(failed))
        for upload_id in waiting:
            self.enqueue(upload_id, schedule)
        return waiting
