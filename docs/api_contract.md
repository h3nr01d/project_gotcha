# API response contract (PRO-31)

Request and response shapes of the upload, analysis, employee and bank endpoints. They are implemented in `backend/app/api/` (PR #27) and follow the accepted MVP decisions recorded in PR #16. The response models in `backend/app/api/schemas.py` and the frontend types in `frontend/src/lib/api-types.ts` must match this file.

## Conventions and access

- All endpoints below require `Authorization: Bearer <Supabase access token>` (NFR-001). Role names are exactly `auditor`, `approver` and `admin` (the `user_roles` constraint and `backend/app/deps.py`).
- `POST /api/uploads` is for `auditor`, matching FR-001. Every read endpoint below is open to all three roles. [ASSUMPTION] These read grants are not confirmed; see Q-024.
- Responses never expose a full bank account number. `bank_account` uses the masked form `******1234` (NFR-003).
- Upload, employee and analysis fields follow accepted decisions and `docs/data_model.md` (migrations 0001 to 0003). Examples use synthetic identifiers and values only.
- IDs in paths are UUIDs; anything else returns `422`.

## Uploads

### Create

`POST /api/uploads` — bearer token; `auditor` role; rate limited to 5 a minute per client. Accepts one CSV file as `multipart/form-data` in the `file` part, plus a required `pay_period` field (DEC-026). A successful request creates a queued job and writes the `upload.created` audit action (FR-044). Response: `202 Accepted`, an upload object.

`pay_period` is the month the payroll run covers, written as the first day of that month in ISO format (`YYYY-MM-01`, for example `2026-12-01`). It is required: a missing or malformed value returns `422`, and the form must ask for it. Every upload object in the responses below carries `pay_period` in the same format. The rules measure attendance and length of service to the last day of that month (`as_of`).

The file is at most `MAX_UPLOAD_MB` (default 10 MB) and 50,000 data rows (FR-001). Headers are matched case-insensitively with common aliases (for example `staff_id`, `ministry`, `account_number`; see `backend/app/domain/parsing.py`).

- Required columns: `employee_ref`, `name`, `department`, `salary` and `bank_account`, plus `bank_name` or `bank_code` (FR-002, FR-003).
- Optional columns: `biometric_id`, `attendance_rate` and `employment_date`.
- Any other column is dropped and listed in `dropped_columns`.

The `upload.created` audit row holds counts only. The `202` body is the upload object plus what the parser accepted with a warning:

- `warnings`: the first 200 accepted-row problems, as `{row, column, type, message}`. Never a cell value.
- `quality`: counts per issue type over the whole file.
- `dropped_columns`: header names the analysis does not use.

Request example (the file contents are synthetic CSV bytes and are not reproduced here):

```text
Content-Type: multipart/form-data
file: synthetic-payroll.csv (text/csv)
pay_period: 2026-12-01
```

Response example:

```json
{
  "id": "11111111-1111-4111-8111-111111111111",
  "filename": "synthetic-payroll.csv",
  "pay_period": "2026-12-01",
  "total_rows": 1,
  "status": "queued",
  "error": null,
  "attempts": 0,
  "created_at": "2026-12-06T12:00:00Z",
  "completed_at": null,
  "warnings": [
    {
      "row": 1,
      "column": "bank_code",
      "type": "unknown_bank",
      "message": "Row 1, bank_code: bank not found in the bank list; row accepted"
    }
  ],
  "quality": {
    "unknown_bank": 1
  },
  "dropped_columns": []
}
```

A file that cannot be used returns `400` with the standard error envelope plus `errors` (the first 200 problems, same shape as `warnings`) and `total_errors`. File-level problems, such as a missing column, have `row: null`. A body over the size limit returns `413`: it is checked from `Content-Length` before the body is read, and again while streaming.

Rejected-file example:

```json
{
  "detail": "The file was not accepted: 1 problem(s) found",
  "status_code": 400,
  "error_id": "33333333-3333-4333-8333-333333333333",
  "errors": [
    {
      "row": 2,
      "column": "salary",
      "type": "invalid_number",
      "message": "Row 2, salary: not a number"
    }
  ],
  "total_errors": 1
}
```

### List recent uploads

`GET /api/uploads?limit=20&offset=0` — bearer token; `auditor`, `approver` or `admin`. `limit` is 1 to 100 (default 20) and `offset` is 0 or more (default 0). Response: `200 OK`, newest first, an `items` array of upload objects plus exact `total` and the requested page.

Response example:

```json
{
  "items": [
    {
      "id": "11111111-1111-4111-8111-111111111111",
      "filename": "synthetic-payroll.csv",
      "pay_period": "2026-12-01",
      "total_rows": 1,
      "status": "completed",
      "error": null,
      "attempts": 1,
      "created_at": "2026-12-06T12:00:00Z",
      "completed_at": "2026-12-06T12:00:02Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### Status

`GET /api/uploads/{upload_id}` — bearer token; `auditor`, `approver` or `admin`. Response: `200 OK`, one upload object with status (`queued`, `processing`, `completed` or `failed`), `attempts`, generic `error`, and timestamps. Unknown IDs return `404`. The lease timestamp, creator ID and source columns are internal fields, not part of this response. Reading the status re-queues a stranded job (FR-005): one whose lease has expired, or that has been queued for longer than one lease.

Response example:

```json
{
  "id": "11111111-1111-4111-8111-111111111111",
  "filename": "synthetic-payroll.csv",
  "pay_period": "2026-12-01",
  "total_rows": 1,
  "status": "processing",
  "error": null,
  "attempts": 1,
  "created_at": "2026-12-06T12:00:00Z",
  "completed_at": null
}
```

## Analysis summary

`GET /api/uploads/{upload_id}/analysis` — bearer token; `auditor`, `approver` or `admin`. Response: `200 OK`, the `analysis_results` fields. An unknown upload ID returns `404`. An upload whose analysis is not complete (queued, processing or failed) returns `409`.

Response example:

```json
{
  "upload_id": "11111111-1111-4111-8111-111111111111",
  "as_of": "2026-12-31",
  "total_employees": 1,
  "flagged_count": 1,
  "estimated_annual_exposure": {
    "high_risk": 0.0,
    "review_required": 1200000.0
  },
  "classification_counts": {
    "VERIFIED": 0,
    "REVIEW_REQUIRED": 1,
    "HIGH_RISK": 0
  },
  "fraud_breakdown": {
    "SHARED_ACCOUNT": 1
  },
  "department_breakdown": [
    {
      "department": "Example Department",
      "total_employees": 1,
      "flagged_count": 1
    }
  ],
  "rules_skipped": [],
  "rule_config": {
    "review_min": 30,
    "high_risk_min": 50
  },
  "analysis_duration_seconds": 0.123,
  "processed_at": "2026-12-06T12:00:02Z"
}
```

`classification_counts` uses the three classifications. `fraud_breakdown` uses stable rule codes (the same codes stored in `employees.rules[]`). `estimated_annual_exposure` sums gross monthly salary by class and multiplies by 12, without a cap (DEC-024). `department_breakdown` reports per-department totals and flagged counts (DEC-026). `flagged_count` equals `REVIEW_REQUIRED` + `HIGH_RISK` (FR-021). `fraud_breakdown` has an entry for every rule that ran, `0` if it fired on no record; skipped rules are absent.

`as_of` is the last day of the pay month. `rules_skipped` lists rule codes not run because the file had no column for them. `rule_config` is the configuration the run used (DEC-028); the example shows only part of it.

## Employees

The employee response projection follows the `employees` columns, except `bank_account` is always masked. `red_flags` follows the approved shape in `docs/detection_rules.md` §3.

### Filtered list

`GET /api/uploads/{upload_id}/employees` — bearer token; `auditor`, `approver` or `admin`. An unknown upload ID returns `404`. Filters from FR-022, all optional:

- `classification`: `VERIFIED`, `REVIEW_REQUIRED` or `HIGH_RISK`
- `rule`: a stable rule code in `employees.rules[]`, e.g. `SHARED_ACCOUNT` (upper-case letters, digits and `_`)
- `review_status`: `OPEN`, `CONFIRMED_GHOST`, `CLEARED` or `ESCALATED`
- `flagged`: `true` returns only `REVIEW_REQUIRED` and `HIGH_RISK` records (default `false`)
- `limit`: page size 1 to 500 (default 50, NFR-008)
- `offset`: zero-based offset (default 0)
- `sort_by`: `row_number` (default) or `fraud_score`; `sort_order`: `asc` (default) or `desc`

Response: `200 OK`, `items`, exact `total`, `limit` and `offset`. Filtering, sorting and paging run in the database, and the response contains no more than 500 employees. `fraud_score` and `classification` are `null` until the analysis has run. `bank_name` and `bank_code` are `null` when the file did not give them or the bank was not found.

Response example for `?classification=REVIEW_REQUIRED&rule=SHARED_ACCOUNT&review_status=OPEN&limit=50&offset=0&sort_by=fraud_score&sort_order=desc`:

```json
{
  "items": [
    {
      "id": "22222222-2222-4222-8222-222222222222",
      "upload_id": "11111111-1111-4111-8111-111111111111",
      "row_number": 1,
      "employee_ref": "EMP-A",
      "name": "EMP-A",
      "department": "Example Department",
      "salary": 100000.0,
      "bank_account": "******1234",
      "bank_name": "Example Bank",
      "bank_code": "TEST-001",
      "biometric_id": null,
      "attendance_rate": 99.8,
      "employment_date": "2020-01-15",
      "fraud_score": 45.0,
      "classification": "REVIEW_REQUIRED",
      "red_flags": [
        {
          "rule": "SHARED_ACCOUNT",
          "rule_id": "DR-004",
          "type": "NETWORK",
          "severity": "HIGH",
          "description": "Bank account receives 5 salaries",
          "evidence": "Account ******1234 linked to 5 employees"
        }
      ],
      "rules": ["SHARED_ACCOUNT"],
      "review_status": "OPEN",
      "review_note": null,
      "review_reason": null,
      "reviewed_by": null,
      "reviewed_at": null
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

### Detail

`GET /api/employees/{employee_id}` — bearer token; `auditor`, `approver` or `admin`. Response: `200 OK`, one employee object using the same projection as the list item; unknown IDs return `404`.

Response example:

```json
{
  "id": "22222222-2222-4222-8222-222222222222",
  "upload_id": "11111111-1111-4111-8111-111111111111",
  "row_number": 1,
  "employee_ref": "EMP-A",
  "name": "EMP-A",
  "department": "Example Department",
  "salary": 100000.0,
  "bank_account": "******1234",
  "bank_name": "Example Bank",
  "bank_code": "TEST-001",
  "biometric_id": null,
  "attendance_rate": 99.8,
  "employment_date": "2020-01-15",
  "fraud_score": 45.0,
  "classification": "REVIEW_REQUIRED",
  "red_flags": [
    {
      "rule": "SHARED_ACCOUNT",
      "rule_id": "DR-004",
      "type": "NETWORK",
      "severity": "HIGH",
      "description": "Bank account receives 5 salaries",
      "evidence": "Account ******1234 linked to 5 employees"
    }
  ],
  "rules": ["SHARED_ACCOUNT"],
  "review_status": "OPEN",
  "review_note": null,
  "review_reason": null,
  "reviewed_by": null,
  "reviewed_at": null
}
```

## Review (FR-024)

### Set a review status

`PATCH /api/employees/{employee_id}/review` — bearer token; `auditor` or `approver` (see below). JSON body:

```json
{
  "status": "CLEARED",
  "expected_status": "OPEN",
  "reason_code": "VERIFIED_IN_PERSON",
  "note": "Verified in person"
}
```

- `status`: the new review status: `OPEN`, `CLEARED`, `CONFIRMED_GHOST` or `ESCALATED`.
- `expected_status`: the status the reviewer saw. If the case has changed since, the request returns `409` and changes nothing, so a stale screen cannot overwrite someone else's decision.
- `reason_code`: required for `CLEARED`, `CONFIRMED_GHOST` and `ESCALATED`, and must be one of that status's codes (PRO-53). A reopen (to `OPEN`) takes none. A missing, mismatched or unknown code returns `422` with `loc: ["body", "reason_code"]`. [ASSUMPTION] the list below is Proposed (DEC-034) until both founders agree it; `GET /api/review/reason-codes` returns it with labels for the review form.
- `note`: required, 1 to 2,000 characters after trimming (FR-024). Account numbers in it are masked before it is stored (NFR-003).

| Status | Reason codes |
|---|---|
| `CONFIRMED_GHOST` | `PERSON_DOES_NOT_EXIST`, `LEFT_STILL_PAID`, `DECEASED_STILL_PAID`, `DUPLICATE_EMPLOYEE`, `PAID_TO_OTHERS_ACCOUNT` |
| `CLEARED` | `VERIFIED_IN_PERSON`, `CONFIRMED_BY_HR`, `LEGITIMATE_SHARED_ACCOUNT`, `DATA_ERROR_CORRECTED`, `KNOWN_EXCEPTION` |
| `ESCALATED` | `NEEDS_HR_CONFIRMATION`, `NEEDS_PHYSICAL_VERIFICATION`, `POSSIBLE_INSIDER_INVOLVEMENT` |

Who may make which change (Q-026, answered 2026-12-25; `backend/app/services/review.py`):

| From | To | Who |
|---|---|---|
| `OPEN` | `CLEARED`, `CONFIRMED_GHOST`, `ESCALATED` | `auditor`, `approver` |
| `ESCALATED` | `CLEARED`, `CONFIRMED_GHOST` | `approver` (DEC-027) |
| `CLEARED`, `CONFIRMED_GHOST`, `ESCALATED` | `OPEN` (reopen) | `approver` |

Any other change, including to the same status, returns `409`; a decided case must be reopened first. The wrong role returns `403`. Escalated cases reach approvers through the `review_status=ESCALATED` filter on the employee list (DEC-027: in-app status only).

The status change and its `employee.reviewed` audit row are written in one database transaction (migration 0005, replacing 0004's function). The audit row holds `before` (`review_status`, `review_reason`, `review_note`) and `after` (`review_status`, `review_reason`, `review_note`, `reviewed_at`). The employee object carries `review_reason` (null while `OPEN`). Response: `200 OK`, the updated employee object. Errors: `404` unknown employee, `409` stale or not allowed, `422` invalid body, note or reason code.

### Review reason codes

`GET /api/review/reason-codes` — bearer token; `auditor`, `approver` or `admin`. The fixed list above, for the review form's dropdown (PRO-53):

```json
{
  "statuses": {
    "CLEARED": [{"code": "VERIFIED_IN_PERSON", "label": "Verified in person"}],
    "CONFIRMED_GHOST": [{"code": "PERSON_DOES_NOT_EXIST", "label": "Person does not exist"}],
    "ESCALATED": [{"code": "NEEDS_HR_CONFIRMATION", "label": "Needs HR confirmation"}]
  }
}
```

(Shortened: each status lists every code in the table above.)

### Review history

`GET /api/employees/{employee_id}/reviews` — bearer token; `auditor`, `approver` or `admin`. Every review decision on the case, oldest first, read from the append-only audit log. Unknown IDs return `404`.

```json
{
  "items": [
    {
      "from_status": "OPEN",
      "to_status": "ESCALATED",
      "reason_code": "NEEDS_HR_CONFIRMATION",
      "note": "Needs HR confirmation",
      "reviewed_by": "44444444-4444-4444-8444-444444444444",
      "reviewed_at": "2026-12-06T12:05:00Z"
    }
  ]
}
```

### Current user

`GET /api/me` — bearer token; any signed-in user, even one with no role. The browser never reads `user_roles`, so the case screen asks here which review buttons to show (PRO-40). `review_actions` maps each current status to the statuses this user may change a case to; a status with no allowed change is absent. The review endpoint still checks every change, so this list only hides buttons.

```json
{
  "id": "44444444-4444-4444-8444-444444444444",
  "roles": ["auditor"],
  "review_actions": { "OPEN": ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"] }
}
```

Errors: `401` no or invalid token, `503` roles could not be read.
## Network graph (FR-025)

`GET /api/uploads/{upload_id}/network` — bearer token; `auditor`, `approver` or `admin`. Records linked by a shared bank account (same bank and number, as DR-004 groups them) or a shared biometric ID (normalised, placeholders ignored, as DR-002). The graph is bipartite: employee nodes connect to account and biometric nodes. A link needs two or more records.

| Query | Default | Meaning |
|---|---|---|
| `include_unflagged` | `false` | `false`: only groups with at least one REVIEW_REQUIRED or HIGH_RISK record, with all their members. `true`: every shared group. Confirmed by Q-027 (2026-12-25) |
| `limit` | `50` | Groups returned, 1 to 200; largest first, ties by first row number. `total_components` counts them all |

```json
{
  "upload_id": "11111111-1111-4111-8111-111111111111",
  "include_unflagged": false,
  "total_components": 1,
  "components": [
    { "id": 1, "employees": 2, "accounts": 1, "biometrics": 0, "flagged": 2, "high_risk": 2, "max_score": 80 }
  ],
  "nodes": [
    { "id": "emp-22222222-2222-4222-8222-222222222222", "kind": "employee", "component": 1, "label": "EMP-0001",
      "employee_id": "22222222-2222-4222-8222-222222222222", "row_number": 1, "department": "Example Department",
      "classification": "HIGH_RISK", "fraud_score": 80, "review_status": "OPEN", "rules": ["SHARED_ACCOUNT"],
      "holders": null, "bank": null },
    { "id": "acc-1", "kind": "account", "component": 1, "label": "******1234", "holders": 2, "bank": "Example Bank",
      "employee_id": null, "row_number": null, "department": null, "classification": null, "fraud_score": null,
      "review_status": null, "rules": [] }
  ],
  "edges": [
    { "id": "emp-22222222-2222-4222-8222-222222222222--acc-1", "source": "emp-22222222-2222-4222-8222-222222222222",
      "target": "acc-1", "kind": "account", "component": 1 }
  ]
}
```

(The example shows one of the two employee nodes.) Account labels are masked; biometric nodes are labelled "Shared biometric ID" and never carry the value; no names are sent. Link-node ids (`acc-1`, `bio-1`) are positional. Employee nodes carry `employee_id` for the case page. Errors: `404` unknown upload, `409` before the analysis completes, `422` bad `limit` or id.

## Payee list (FR-026)

The MVP's output (DEC-029): an approved/blocked list the client's own payroll system pays from. A record is `APPROVED` when it is `VERIFIED`, or when a reviewer marked it `CLEARED`. Every other record is `BLOCKED`, with a fixed reason. Review decisions win over the detection result, and unexpected values fail closed (`BLOCKED`).

| Review status | Classification | Status | Reason |
|---|---|---|---|
| `CLEARED` | any | APPROVED | Cleared by a reviewer |
| `CONFIRMED_GHOST` | any | BLOCKED | Confirmed ghost worker by a reviewer |
| `ESCALATED` | any | BLOCKED | Escalated; awaiting an approver |
| `OPEN` | `VERIFIED` | APPROVED | Verified; no rule reached the review threshold |
| `OPEN` | `REVIEW_REQUIRED` | BLOCKED | Flagged for review; not yet reviewed |
| `OPEN` | `HIGH_RISK` | BLOCKED | High risk; not yet reviewed |
| `OPEN` | none | BLOCKED | Not analysed |

Both endpoints take the employee list's filters (`classification`, `rule`, `review_status`, `flagged`), so the export matches the list on screen. Both are open to `auditor`, `approver` or `admin`, and return `404` for an unknown upload and `409` until its analysis is complete.

### CSV

`GET /api/uploads/{upload_id}/payee-list.csv` — bearer token. Response: `200 OK`, `text/csv; charset=utf-8`, with `Content-Disposition: attachment; filename="payee-list-YYYY-MM-<first 8 of upload id>.csv"` (exposed to the browser through CORS) and `Cache-Control: no-store`.

- The body starts with a UTF-8 BOM so spreadsheets read names correctly. Rows are in `row_number` order, and lines end in CRLF.
- Columns: `row_number`, `employee_ref`, `name`, `department`, `salary`, `bank_name`, `bank_code`, `bank_account`, `payee_status`, `reason`, `classification`, `fraud_score`, `rules` (`;`-separated codes) and `review_status`.
- `bank_account` is always masked, `******1234` (NFR-003); full numbers never leave the backend (DEC-030). Payroll staff match rows on `employee_ref`.
- A cell starting with `=`, `+`, `-`, `@`, tab or carriage return gets a leading `'`, so a spreadsheet shows it as text instead of running it.
- The file is streamed 500 rows at a time. Each download writes a `payee_list.exported` audit row with the filters and row count, no personal data (FR-044).

### Counts

`GET /api/uploads/{upload_id}/payee-list` — bearer token. Response: `200 OK`, the counts the CSV would contain, for the export screen (PRO-44):

```json
{
  "upload_id": "11111111-1111-4111-8111-111111111111",
  "total": 100,
  "approved": 88,
  "blocked": 12,
  "reasons": [
    { "payee_status": "APPROVED", "reason": "Verified; no rule reached the review threshold", "count": 88 },
    { "payee_status": "BLOCKED", "reason": "Flagged for review; not yet reviewed", "count": 8 },
    { "payee_status": "BLOCKED", "reason": "High risk; not yet reviewed", "count": 4 }
  ]
}
```

## Banks

`GET /api/banks` — bearer token; `auditor`, `approver` or `admin`. No request body or filters. Response: `200 OK`, `{code, name}` for each active bank, sorted by name. This is reference data, not a payout feature, and stays in the MVP (FR-035). The source is the `banks` table seeded from a current CBN/NIBSS list (DEC-026).

Response example:

```json
{
  "items": [
    {
      "code": "TEST-001",
      "name": "Example Bank"
    }
  ]
}
```

## Standard error response

Every error uses one envelope with safe messages only, including Starlette's own 404s, rate limits and unhandled failures. The `error_id` is also written to the server log with the method, path and status, so support can match the two:

```json
{
  "detail": "Upload not found",
  "status_code": 404,
  "error_id": "33333333-3333-4333-8333-333333333333"
}
```

For validation failures, `detail` is an array of `{loc, msg, type}` entries; submitted values are never echoed. A rejected CSV adds `errors` and `total_errors` (see Create). Status codes:

- `400`: the CSV cannot be used
- `401`: missing or invalid bearer token
- `403`: the user's role may not do this
- `404`: unknown ID
- `409`: the analysis (and so the payee list) is not ready, or a review conflicts with the case's current status
- `413`: the file is too large
- `422`: request validation, including a bad `pay_period`
- `429`: rate limited, with `Retry-After`
- `500`: unexpected failure

## Open points

- Q-024: the read grants above (all three roles), and whether `admin` may also create uploads, are an `[ASSUMPTION]` until confirmed.
- Q-025: the `banks` columns (`code`, `name`, `active`, `aliases`) are an `[ASSUMPTION]`. The table must be seeded from a current, verified CBN/NIBSS list (DEC-026, DEPLOY.md).
- Q-026: answered 2026-12-25, keep the review roles as built.
- Review reason codes (PRO-53) are built as `reason_code`; the list is DEC-034, Proposed until both founders agree.
- Q-027: answered 2026-12-25, keep the network graph default as built.
