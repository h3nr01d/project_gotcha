"""End-to-end check of a deployed Gotcha stack through its API (PRO-48; docs/test_plan.md §6).

Usage, from the repository root:

    export GOTCHA_E2E_AUDITOR_TOKEN   # paste at the prompt instead: see below
    python3 scripts/e2e_check.py https://gotcha-api.onrender.com

It signs in as user A (auditor) and user B (approver), uploads a synthetic
payroll file from sample_data/, waits for the analysis and then checks, through
the same API the web app uses:

- results and cases agree (§6.4), and the network graph is masked and links to
  real cases (§6.6);
- A clears one flagged case, confirms one as a ghost and escalates one; A cannot
  resolve the escalation (DEC-027); B resolves it; every decision and its history
  persist (§6.7);
- the payee list counts and CSV match those decisions (§6.8);
- no response, CSV included, carries a full account number from the file, and
  names appear only where they belong (§6.5).

Steps that need a person (restarting the backend mid-job, the browser's network
tab, clicking the graph, reading the audit log) are printed at the end, with the
SQL to run for the audit log and to delete the test data.

Tokens. Sign in to the web app as each user, open the browser's developer tools,
Network tab, and click any request to the API: copy the value of its
`Authorization` request header (with or without "Bearer "). Give it in the
environment variable, or leave the variable unset and paste it at the hidden
prompt. Tokens expire after about an hour. They are never printed. If one user
holds both roles, give only the auditor token; the DEC-027 check is then skipped.

    GOTCHA_E2E_AUDITOR_TOKEN   user A: needs the auditor role
    GOTCHA_E2E_APPROVER_TOKEN  user B: needs the approver role

Safety. It stops before uploading if the API is not in mock mode (MOCK_SQUAD).
It uploads only files inside sample_data/, which are generated, never real
payroll. It prints no names, account numbers or tokens. Exit code 0 when every
check passes, 1 when one fails, 2 when it could not run.
"""

from __future__ import annotations

import argparse
import csv
import getpass
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "sample_data"
DEFAULT_SAMPLE = SAMPLE_DIR / "payroll_100.csv"

AUDITOR_ENV = "GOTCHA_E2E_AUDITOR_TOKEN"
APPROVER_ENV = "GOTCHA_E2E_APPROVER_TOKEN"

ACCOUNT_LIKE = "9900001234"  # synthetic; the API must store it masked (NFR-003)
MASKED = re.compile(r"^\*+\d{4}$")
_UUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
# Ten or more digits (a NUBAN is ten), not part of a decimal such as an exposure of 1234568000.0;
# the file's own account numbers are matched exactly as well.
_LONG_NUMBER = re.compile(r"(?<![\d.])\d{10,}(?!\d|\.\d)")

# Header names as backend/app/domain/parsing.py reads them.
NAME_HEADERS = {"name", "full_name", "employee_name", "staff_name"}
ACCOUNT_HEADERS = {"bank_account", "account_number", "account_no", "nuban", "bank_account_number"}

# The only responses that may carry names (docs/api_contract.md).
NAMES_ALLOWED = (
    re.compile(r"^/api/uploads/[^/]+/employees(\?|$)"),
    re.compile(r"^/api/employees/[^/?]+$"),
    re.compile(r"^/api/employees/[^/?]+/review$"),  # returns the updated case
    re.compile(r"^/api/uploads/[^/]+/payee-list\.csv(\?|$)"),
)


class Stop(Exception):
    """A check failed that later steps depend on."""


# --- HTTP -------------------------------------------------------------------


@dataclass
class Reply:
    status: int
    headers: Dict[str, str]  # lower-case names
    body: bytes

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    @property
    def text(self) -> str:
        return self.body.decode("utf-8-sig", errors="replace")


Multipart = Tuple[Dict[str, str], Tuple[str, str, bytes, str]]  # fields, (part, filename, bytes, type)


class HttpApi:
    """The deployed API over HTTPS, with the standard library only."""

    def __init__(self, base_url: str, timeout: float = 90.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout  # a sleeping free Render service takes up to a minute to wake

    def send(
        self, method: str, path: str, token: Optional[str] = None, json_body=None, multipart: Optional[Multipart] = None
    ) -> Reply:
        headers = {"Accept": "application/json, text/csv"}
        data = None
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if json_body is not None:
            data = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        if multipart is not None:
            data, headers["Content-Type"] = _encode_multipart(*multipart)
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                return Reply(resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read())
        except urllib.error.HTTPError as exc:
            return Reply(exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read())
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise Stop(f"{method} {path}: could not reach the API ({type(exc).__name__})") from None


def _encode_multipart(fields: Dict[str, str], file: Tuple[str, str, bytes, str]) -> Tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = io.BytesIO()
    for name, value in fields.items():
        out.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    part, filename, content, ctype = file
    out.write(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{part}"; filename="{filename}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n".encode()
    )
    out.write(content)
    out.write(f"\r\n--{boundary}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={boundary}"


# --- Report -----------------------------------------------------------------


@dataclass
class Report:
    out: Callable[[str], None] = print
    passed: List[str] = field(default_factory=list)
    failed: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)

    def check(self, step: str, label: str, ok: bool, detail: str = "") -> bool:
        line = f"{step} {label}" + (f" ({detail})" if detail else "")
        (self.passed if ok else self.failed).append(line)
        self.out(("PASS  " if ok else "FAIL  ") + line)
        return ok

    def skip(self, step: str, label: str, why: str) -> None:
        line = f"{step} {label} ({why})"
        self.skipped.append(line)
        self.out("SKIP  " + line)

    def require(self, step: str, label: str, ok: bool, detail: str = "") -> None:
        if not self.check(step, label, ok, detail):
            raise Stop(f"{step} {label}: later steps depend on it")


# --- The sample file --------------------------------------------------------


@dataclass
class Sample:
    path: Path
    content: bytes
    rows: int
    accounts: List[str]  # digits only; never printed
    names: List[str]  # never printed


def _header_key(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().strip("%").strip().lower())


def load_sample(path: Path) -> Sample:
    path = path.resolve()
    if SAMPLE_DIR.resolve() not in path.parents:
        raise Stop(f"only files inside {SAMPLE_DIR.name}/ are uploaded: they are synthetic, never real payroll")
    content = path.read_bytes()
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig")))
    header = [_header_key(h) for h in next(reader)]
    name_col = next((i for i, h in enumerate(header) if h in NAME_HEADERS), None)
    account_col = next((i for i, h in enumerate(header) if h in ACCOUNT_HEADERS), None)
    if name_col is None or account_col is None:
        raise Stop(f"{path.name} has no name or bank account column")
    rows, accounts, names = 0, set(), set()
    for row in reader:
        if not any(cell.strip() for cell in row):
            continue
        rows += 1
        if len(row) > account_col:
            digits = re.sub(r"\D", "", row[account_col])
            if len(digits) >= 6:
                accounts.add(digits)
        if len(row) > name_col and len(row[name_col].strip()) >= 4:
            names.add(row[name_col].strip().casefold())
    return Sample(path, content, rows, sorted(accounts), sorted(names))


def _mask(digits: str) -> str:
    return "******" + digits[-4:]


# --- The run ----------------------------------------------------------------


class Checker:
    def __init__(
        self,
        api,
        report: Report,
        sample: Sample,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.api = api
        self.report = report
        self.sample = sample
        self.sleep = sleep
        self.clock = clock
        self.seen: List[Tuple[str, Reply]] = []  # every response, for the privacy sweep

    def call(self, method: str, path: str, token: Optional[str] = None, **kwargs) -> Reply:
        reply = self.api.send(method, path, token=token, **kwargs)
        self.seen.append((f"{method} {path}", reply))
        return reply

    def json_or_stop(self, reply: Reply, what: str):
        try:
            return reply.json()
        except ValueError:
            raise Stop(f"{what}: HTTP {reply.status}, not JSON") from None

    # §6.1 and preflight
    def preflight(self, auditor: str, approver: str) -> Dict[str, dict]:
        r = self.call("GET", "/")
        self.report.require(
            "pre", "the API answers", r.status == 200 and _get(r, "service") == "gotcha-api", f"HTTP {r.status}"
        )
        r = self.call("GET", "/api/health")
        health = self.json_or_stop(r, "GET /api/health")
        self.report.require(
            "§6.9",
            "the API is in mock mode: no money can move (MOCK_SQUAD=true)",
            health.get("squad_mode") == "mock",
            f"squad_mode={health.get('squad_mode')}",
        )
        self.report.require(
            "pre",
            "the API reaches the database",
            r.status == 200 and health.get("database") == "connected",
            f"HTTP {r.status}",
        )
        r = self.call("GET", "/api/uploads")
        self.report.check("§6.1", "a request without a token is refused", r.status == 401, f"HTTP {r.status}")
        me = {}
        for who, token, role in (("A", auditor, "auditor"), ("B", approver, "approver")):
            r = self.call("GET", "/api/me", token)
            self.report.require("§6.1", f"user {who}'s token is accepted", r.status == 200, f"HTTP {r.status}")
            me[who] = r.json()
            self.report.require("§6.1", f"user {who} holds the {role} role", role in me[who].get("roles", []))
        return me

    # §6.2
    def upload(self, auditor: str, pay_period: str, timeout: float, poll: float) -> dict:
        s = self.sample
        r = self.call(
            "POST",
            "/api/uploads",
            auditor,
            multipart=({"pay_period": pay_period}, ("file", s.path.name, s.content, "text/csv")),
        )
        self.report.require("§6.2", "the upload is accepted", r.status == 202, f"HTTP {r.status}")
        upload = r.json()
        self.report.check(
            "§6.2", "the upload starts queued", upload.get("status") == "queued", f"status={upload.get('status')}"
        )
        self.report.check(
            "§6.2",
            "every row of the file was read",
            upload.get("total_rows") == s.rows,
            f"{upload.get('total_rows')} of {s.rows}",
        )
        self.report.check("§6.2", "the pay period is stored", upload.get("pay_period") == pay_period)
        deadline = self.clock() + timeout
        statuses = [upload.get("status")]
        while upload.get("status") in ("queued", "processing") and self.clock() < deadline:
            self.sleep(poll)
            r = self.call("GET", f"/api/uploads/{upload['id']}", auditor)
            if r.status == 200:
                upload = r.json()
                if upload.get("status") != statuses[-1]:
                    statuses.append(upload.get("status"))
        self.report.require(
            "§6.2",
            "the analysis completes",
            upload.get("status") == "completed",
            " -> ".join(str(x) for x in statuses) + f", attempts={upload.get('attempts')}",
        )
        return upload

    # §6.4
    def results(self, auditor: str, upload: dict) -> dict:
        uid = upload["id"]
        r = self.call("GET", f"/api/uploads/{uid}/analysis", auditor)
        self.report.require("§6.4", "the results load", r.status == 200, f"HTTP {r.status}")
        a = r.json()
        counts = a.get("classification_counts", {})
        total, flagged = a.get("total_employees"), a.get("flagged_count")
        self.report.check(
            "§6.4",
            "results count every row",
            total == upload.get("total_rows"),
            f"{total} of {upload.get('total_rows')}",
        )
        self.report.check("§6.4", "the classes add up to the total", sum(counts.values()) == total)
        self.report.check(
            "§6.4",
            "flagged = review required + high risk",
            flagged == counts.get("REVIEW_REQUIRED", 0) + counts.get("HIGH_RISK", 0),
            f"{flagged}",
        )
        departments = a.get("department_breakdown", [])
        self.report.check(
            "§6.4",
            "the department breakdown adds up",
            sum(d.get("total_employees", 0) for d in departments) == total
            and sum(d.get("flagged_count", 0) for d in departments) == flagged,
        )
        cases = self._total(auditor, uid, "flagged=true")
        self.report.check(
            "§6.4",
            "the flagged count is the same on results and cases",
            cases == flagged,
            f"results {flagged}, cases {cases}",
        )
        for cls in ("VERIFIED", "REVIEW_REQUIRED", "HIGH_RISK"):
            n = self._total(auditor, uid, f"classification={cls}")
            self.report.check(
                "§6.4",
                f"the {cls} filter matches the results",
                n == counts.get(cls, 0),
                f"results {counts.get(cls, 0)}, list {n}",
            )
        self.report.require(
            "§6.7", "there are at least three flagged cases to review", (flagged or 0) >= 3, f"{flagged}"
        )
        return a

    def _total(self, token: str, upload_id: str, query: str) -> Optional[int]:
        r = self.call("GET", f"/api/uploads/{upload_id}/employees?{query}&limit=1", token)
        return r.json().get("total") if r.status == 200 else None

    # §6.6
    def network(self, auditor: str, upload_id: str) -> None:
        r = self.call("GET", f"/api/uploads/{upload_id}/network", auditor)
        if not self.report.check("§6.6", "the network graph loads", r.status == 200, f"HTTP {r.status}"):
            return
        g = r.json()
        nodes = g.get("nodes", [])
        self.report.check(
            "§6.6",
            "the graph shows at least one shared-account group",
            any(n.get("kind") == "account" for n in nodes),
            f"{g.get('total_components')} groups",
        )
        accounts = [n for n in nodes if n.get("kind") == "account"]
        self.report.check(
            "§6.6",
            "account labels are masked",
            all(MASKED.match(str(n.get("label", ""))) for n in accounts),
            f"account nodes: {len(accounts)}",
        )
        people = [n for n in nodes if n.get("kind") == "employee"][:5]
        opened = [self.call("GET", f"/api/employees/{n.get('employee_id')}", auditor).status for n in people]
        self.report.check(
            "§6.6",
            "employee nodes open their case",
            bool(people) and all(s == 200 for s in opened),
            f"{opened.count(200)} of {len(people)} opened",
        )

    # §6.7
    def review(self, auditor: str, approver: str, me: Dict[str, dict], upload_id: str) -> Dict[str, str]:
        r = self.call("GET", "/api/review/reason-codes", auditor)
        self.report.require("§6.7", "the reason codes load", r.status == 200, f"HTTP {r.status}")
        codes = {status: [c["code"] for c in items] for status, items in r.json().get("statuses", {}).items()}
        r = self.call(
            "GET",
            f"/api/uploads/{upload_id}/employees?flagged=true&review_status=OPEN"
            "&sort_by=fraud_score&sort_order=desc&limit=3",
            auditor,
        )
        items = r.json().get("items", []) if r.status == 200 else []
        self.report.require("§6.7", "three open flagged cases are listed", len(items) == 3, f"{len(items)}")
        cleared, ghost, escalated = (e["id"] for e in items)
        plan = [
            (cleared, "CLEARED", f"E2E check: confirmed by HR; salary paid into {ACCOUNT_LIKE}"),
            (ghost, "CONFIRMED_GHOST", "E2E check: confirmed as a ghost worker"),
            (escalated, "ESCALATED", "E2E check: needs an approver"),
        ]
        for eid, status, note in plan:
            r = self._review(auditor, eid, status, "OPEN", codes, note)
            self.report.check(
                "§6.7",
                f"A sets a case to {status}",
                r.status == 200 and _get(r, "review_status") == status,
                f"HTTP {r.status}",
            )

        r = self.call("GET", f"/api/uploads/{upload_id}/employees?review_status=ESCALATED", approver)
        waiting = [e["id"] for e in r.json().get("items", [])] if r.status == 200 else []
        self.report.check("§6.7", "B sees the escalated case in the ESCALATED filter (DEC-027)", escalated in waiting)

        if "approver" in me["A"].get("roles", []):
            self.report.skip("§6.7", "A cannot resolve an escalated case", "user A also holds the approver role")
        else:
            r = self._review(auditor, escalated, "CLEARED", "ESCALATED", codes, "E2E check: auditor tries to resolve")
            self.report.check(
                "§6.7", "A cannot resolve an escalated case (DEC-027)", r.status == 403, f"HTTP {r.status}"
            )
        r = self._review(approver, escalated, "CLEARED", "OPEN", codes, "E2E check: stale screen")
        self.report.check("§6.7", "a stale decision is refused", r.status == 409, f"HTTP {r.status}")
        r = self._review(approver, escalated, "CLEARED", "ESCALATED", codes, "E2E check: approver resolves")
        self.report.check(
            "§6.7",
            "B resolves the escalated case",
            r.status == 200 and _get(r, "review_status") == "CLEARED",
            f"HTTP {r.status}",
        )

        expected = {cleared: "CLEARED", ghost: "CONFIRMED_GHOST", escalated: "CLEARED"}
        for eid, status in expected.items():
            r = self.call("GET", f"/api/employees/{eid}", auditor)
            self.report.check(
                "§6.7", f"the {status} decision persists", r.status == 200 and _get(r, "review_status") == status
            )
        r = self.call("GET", f"/api/employees/{cleared}", auditor)
        note = str(_get(r, "review_note") or "")
        self.report.check(
            "§6.7",
            "an account number in a note is stored masked",
            _mask(ACCOUNT_LIKE) in note and ACCOUNT_LIKE not in note,
        )

        r = self.call("GET", f"/api/employees/{escalated}/reviews", auditor)
        history = r.json().get("items", []) if r.status == 200 else []
        steps = [(h.get("from_status"), h.get("to_status")) for h in history]
        self.report.check(
            "§6.7",
            "the escalated case's history lists both decisions",
            steps == [("OPEN", "ESCALATED"), ("ESCALATED", "CLEARED")],
            f"{len(steps)} entries",
        )
        self.report.check(
            "§6.7",
            "the history names who decided",
            [h.get("reviewed_by") for h in history] == [me["A"].get("id"), me["B"].get("id")],
        )
        return expected

    def _review(self, token: str, eid: str, status: str, expected: str, codes, note: str) -> Reply:
        body = {
            "status": status,
            "expected_status": expected,
            "note": note,
            "reason_code": (codes.get(status) or [None])[0],
        }
        return self.call("PATCH", f"/api/employees/{eid}/review", token, json_body=body)

    # §6.8
    def payee_counts(self, token: str, upload_id: str) -> dict:
        r = self.call("GET", f"/api/uploads/{upload_id}/payee-list", token)
        self.report.require("§6.8", "the payee list counts load", r.status == 200, f"HTTP {r.status}")
        return r.json()

    def payee_list(self, auditor: str, upload_id: str, before: dict, decided: Dict[str, str]) -> None:
        after = self.payee_counts(auditor, upload_id)
        cleared = sum(1 for s in decided.values() if s == "CLEARED")
        self.report.check(
            "§6.8",
            "each cleared case moved to approved",
            after.get("approved") == before.get("approved", 0) + cleared,
            f"approved {before.get('approved')} -> {after.get('approved')}",
        )
        self.report.check(
            "§6.8",
            "approved + blocked = total",
            after.get("approved", 0) + after.get("blocked", 0) == after.get("total"),
        )
        r = self.call("GET", f"/api/uploads/{upload_id}/payee-list.csv", auditor)
        if not self.report.check("§6.8", "the payee list CSV downloads", r.status == 200, f"HTTP {r.status}"):
            return
        self.report.check(
            "§6.8",
            "the CSV is sent as a download that is not cached",
            r.headers.get("content-type", "").startswith("text/csv")
            and "attachment" in r.headers.get("content-disposition", "")
            and "no-store" in r.headers.get("cache-control", ""),
        )
        rows = list(csv.DictReader(io.StringIO(r.text)))
        self.report.check(
            "§6.8", "the CSV has one row per record", len(rows) == after.get("total"), f"{len(rows)} rows"
        )
        self.report.check(
            "§6.8",
            "the CSV's approved rows match the counts",
            sum(1 for row in rows if row.get("payee_status") == "APPROVED") == after.get("approved"),
        )
        self.report.check(
            "§6.8",
            "every account in the CSV is masked",
            all(MASKED.match(row.get("bank_account") or "******0000") for row in rows),
        )
        by_row = {}
        for eid in decided:
            d = self.call("GET", f"/api/employees/{eid}", auditor)
            if d.status == 200:
                by_row[str(_get(d, "row_number"))] = eid
        wanted = {
            "CLEARED": ("APPROVED", "Cleared by a reviewer"),
            "CONFIRMED_GHOST": ("BLOCKED", "Confirmed ghost worker by a reviewer"),
        }
        outcomes = [
            (row.get("payee_status"), row.get("reason")) == wanted[decided[by_row[row["row_number"]]]]
            for row in rows
            if row.get("row_number") in by_row
        ]
        self.report.check(
            "§6.8",
            "each reviewed record's CSV row matches its decision",
            len(outcomes) == len(decided) and all(outcomes),
        )

    # §6.5
    def privacy(self) -> None:
        leaks, names = [], []
        accounts = set(self.sample.accounts)
        for where, reply in self.seen:
            text = reply.text
            plain = _UUID.sub("-", text)
            for match in _LONG_NUMBER.finditer(plain):
                leaks.append(f"{where}: {len(match.group())}-digit number {_mask(match.group())}")
            for acct in sorted(accounts.intersection(re.findall(r"\d{6,}", plain)))[:1]:
                leaks.append(f"{where}: an account number from the file, {_mask(acct)}")
            path = where.split(" ", 1)[1]
            if not any(p.match(path) for p in NAMES_ALLOWED):
                lowered = text.casefold()
                if any(name in lowered for name in self.sample.names):
                    names.append(where)
        self.report.check(
            "§6.5",
            "no response carries a full account number",
            not leaks,
            f"{len(self.seen)} responses checked" if not leaks else "; ".join(leaks[:5]),
        )
        self.report.check(
            "§6.5", "names appear only on the case list, the case page and the CSV", not names, "; ".join(names[:5])
        )


def _get(reply: Reply, key: str):
    try:
        body = reply.json()
    except ValueError:
        return None
    return body.get(key) if isinstance(body, dict) else None


def run(
    api,
    auditor: str,
    approver: str,
    sample: Sample,
    pay_period: str,
    report: Report,
    timeout: float = 300.0,
    poll: float = 3.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Optional[dict]:
    """Run every automated check; return the upload, or None if the run stopped before one."""
    c = Checker(api, report, sample, sleep, clock)
    upload = None
    decided: Dict[str, str] = {}
    try:
        me = c.preflight(auditor, approver)
        upload = c.upload(auditor, pay_period, timeout, poll)
        c.results(auditor, upload)
        before = c.payee_counts(auditor, upload["id"])
        c.network(auditor, upload["id"])
        decided = c.review(auditor, approver, me, upload["id"])
        c.payee_list(auditor, upload["id"], before, decided)
    except Stop as exc:
        report.failed.append(str(exc))
        report.out(f"STOP  {exc}")
    finally:
        if c.seen:
            c.privacy()
    _manual(report.out, upload, decided)
    return upload


def _manual(out: Callable[[str], None], upload: Optional[dict], decided: Dict[str, str]) -> None:
    out("")
    out("Still to check by hand (docs/test_plan.md §6):")
    out("  §6.3  Upload payroll_10000.csv in the web app, restart the service in Render while it is processing;")
    out("        the upload still reaches Completed, with attempts = 2.")
    out("  §6.5  With the browser's Network tab open, use every page: no response shows a full account number,")
    out("        and there are no requests to ...supabase.co/rest/v1/.")
    out("  §6.6  On the network page, clicking a record opens its case.")
    out("  §6.9  No request goes to a payment provider (Network tab).")
    if upload is None:
        return
    targets = [upload["id"], *decided]
    ids = ", ".join(f"'{t}'" for t in targets)
    reviews = 4 if decided else 0
    out("  §6.10 In Supabase's SQL Editor, run:")
    out("")
    out("        select action, count(*) as audit_rows,")
    out("               count(*) filter (where concat(before::text, after::text) ~ '[0-9]{10}') as unmasked")
    out("        from public.audit_log")
    out(f"        where target_id in ({ids})")
    out("        group by action order by action;")
    out("")
    out(f"        Expect: employee.reviewed {reviews}, payee_list.exported 1, upload.created 1;")
    out("        unmasked 0 on every row. Refused decisions add no row.")
    out("")
    out("To delete the test data afterwards (the audit rows stay; they are append-only):")
    out(f"        delete from public.uploads where id = '{upload['id']}';")


# --- Command line -----------------------------------------------------------


def read_token(env: str, prompt: str, ask: Callable[[str], str] = getpass.getpass) -> str:
    value = os.environ.get(env, "").strip()
    if not value and sys.stdin.isatty():
        value = ask(prompt).strip()
    return re.sub(r"^bearer\s+", "", value, flags=re.IGNORECASE)


def last_month() -> str:
    first = date.today().replace(day=1)
    return (first - timedelta(days=1)).replace(day=1).isoformat()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "api_url",
        nargs="?",
        default=os.environ.get("API_URL", ""),
        help="the API's address, e.g. https://gotcha-api.onrender.com (or set API_URL)",
    )
    parser.add_argument("--file", type=Path, default=DEFAULT_SAMPLE, help="a synthetic file in sample_data/")
    parser.add_argument("--pay-period", default=last_month(), help="YYYY-MM-01 (default: last month)")
    parser.add_argument("--timeout", type=float, default=300.0, help="seconds to wait for the analysis")
    args = parser.parse_args(argv)
    if not args.api_url:
        parser.print_usage()
        return 2
    if not re.fullmatch(r"\d{4}-\d{2}-01", args.pay_period):
        print("--pay-period must be the first day of a month, YYYY-MM-01")
        return 2
    try:
        sample = load_sample(args.file)
    except (Stop, OSError, UnicodeDecodeError, StopIteration) as exc:
        print(f"Cannot use {args.file.name}: {exc}")
        return 2
    auditor = read_token(AUDITOR_ENV, "User A (auditor) token: ")
    if not auditor:
        print(f"Set {AUDITOR_ENV}, or run this in a terminal to paste the token at the prompt.")
        return 2
    approver = read_token(APPROVER_ENV, "User B (approver) token, or Enter if user A is also an approver: ")
    approver = approver or auditor

    report = Report()
    print(
        f"End-to-end check of {args.api_url} with {sample.path.name} ({sample.rows} rows), pay period {args.pay_period}"
    )
    upload = run(HttpApi(args.api_url), auditor, approver, sample, args.pay_period, report, timeout=args.timeout)
    print("")
    print(
        f"Result: {len(report.passed)} passed, {len(report.failed)} failed, {len(report.skipped)} skipped"
        + (f"; upload {upload['id']}" if upload else "")
    )
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
