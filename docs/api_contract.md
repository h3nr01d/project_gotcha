# API response contract (PRO-31)

This draft publishes request and response shapes for the planned upload, analysis, employee and bank endpoints; it does not implement routes. Shapes follow accepted MVP decisions; the current migration may need updates during implementation.

## Conventions and access

- All endpoints below require `Authorization: Bearer <Supabase access token>` (NFR-001). Role names are exactly `auditor`, `approver` and `admin` (the `user_roles` constraint and `backend/app/deps.py`).
- `POST /api/uploads` is for `auditor`, matching FR-001. Read endpoints are proposed for all three roles; endpoint-specific read grants are not yet specified.
- Responses never expose a full bank account number. `bank_account` uses the masked form `******1234` (NFR-003).
- Upload, employee and analysis fields follow accepted decisions and `docs/data_model.md`. Examples use synthetic identifiers and values only.
- These are planned response shapes. The current backend has no corresponding P3 endpoint routers or Pydantic response models.

## Uploads

### Create

`POST /api/uploads` — bearer token; `auditor` role. Accepts one CSV file as `multipart/form-data` in the `file` part, plus a required `pay_period` field (DEC-026). A successful request creates a queued job and writes the `upload.created` audit action (FR-044). Response: `202 Accepted`, an upload object.

`pay_period` is the month the payroll run covers, written as the first day of that month in ISO format (`YYYY-MM-01`, for example `2026-12-01`). It is required: a missing or malformed value returns `422`, and the form must ask for it. Every upload object in the responses below carries `pay_period` in the same format.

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
  "completed_at": null
}
```

### List recent uploads

`GET /api/uploads?limit=20&offset=0` — bearer token; `auditor`, `approver` or `admin` (proposed). Query parameters are `limit` and `offset`. Response: `200 OK`, an `items` array of upload objects plus exact `total` and the requested page.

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

`GET /api/uploads/{upload_id}` — bearer token; `auditor`, `approver` or `admin` (proposed). Response: `200 OK`, one upload object with status (`queued`, `processing`, `completed` or `failed`), `attempts`, generic `error`, and timestamps. Unknown IDs return `404`. The lease timestamp and creator ID are internal fields, not part of this response. FR-005 specifies recovery of an expired lease when status is read.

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

`GET /api/uploads/{upload_id}/analysis` — bearer token; `auditor`, `approver` or `admin` (proposed). The nested path is a proposed route for the summary described by PRO-31 and the implementation plan. Response: `200 OK`, the `analysis_results` fields; an unknown upload ID returns `404`.

Response example:

```json
{
  "upload_id": "11111111-1111-4111-8111-111111111111",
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
  "analysis_duration_seconds": 0.123,
  "processed_at": "2026-12-06T12:00:02Z"
}
```

`classification_counts` uses the three classifications. `fraud_breakdown` uses stable rule codes (the same codes stored in `employees.rules[]`). `estimated_annual_exposure` sums gross monthly salary by class and multiplies by 12, without a cap (DEC-024). `department_breakdown` reports per-department totals and flagged counts (DEC-026).

## Employees

The employee response projection follows the `employees` columns, except `bank_account` is always masked. `red_flags` follows the approved shape in `docs/detection_rules.md` §3.

### Filtered list

`GET /api/uploads/{upload_id}/employees` — bearer token; `auditor`, `approver` or `admin` (proposed). Supported filters from FR-022:

- `classification`: `VERIFIED`, `REVIEW_REQUIRED` or `HIGH_RISK`
- `rule`: a stable rule code in `employees.rules[]`, e.g. `SHARED_ACCOUNT`
- `review_status`: `OPEN`, `CONFIRMED_GHOST`, `CLEARED` or `ESCALATED`
- `limit`: required page size, maximum `500` (NFR-008)
- `offset`: required zero-based offset
- `sort_by` / `sort_order`: proposed values `row_number` or `fraud_score`, and `asc` or `desc`

Response: `200 OK`, `items`, exact `total`, `limit` and `offset`. The response contains no more than 500 employees.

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

`GET /api/employees/{employee_id}` — bearer token; `auditor`, `approver` or `admin` (proposed). Response: `200 OK`, one employee object using the same projection as the list item; unknown IDs return `404`.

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
  "reviewed_by": null,
  "reviewed_at": null
}
```

## Banks

`GET /api/banks` — bearer token; `auditor`, `approver` or `admin` (proposed). No request body or filters. Response: `200 OK`, a list of `{code, name}` values for active banks. This is reference data, not a payout feature, and stays in the MVP (FR-035). The source is the `banks` table seeded from a current CBN/NIBSS list (DEC-026).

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

Proposed envelope for errors, with safe messages only:

```json
{
  "detail": "Upload not found",
  "status_code": 404,
  "error_id": "33333333-3333-4333-8333-333333333333"
}
```

For validation failures, `detail` may be an array of `{loc, msg, type}` entries and must not contain submitted values. Use `401` for missing/invalid bearer tokens, `403` for insufficient roles, `404` for unknown IDs, `422` for request validation, and `500` for unexpected failures. The issue requires an `error_id` and no personal data.

## Open points

- PRO-31 and `docs/implementation_plan.md` describe the summary and employee detail but do not settle their URL paths; the nested analysis path and employee-ID path above are proposed.
- The source documents do not specify upload-list pagination, page defaults, or employee sort-field/order defaults. This draft uses `limit`/`offset`; employee `limit` is capped at 500. Confirm query parameter defaults and allowed sort fields before implementation.
- Read-role grants and whether `admin` may create uploads are not specified per endpoint. `auditor` for create follows FR-001; shared read access is a proposal, not an established authorization policy.
- The complete `fraud_breakdown` object contract is not defined by the schema.
- Current `backend/app/main.py` includes `error_id` for unhandled 500s, while its HTTP, validation and rate-limit handlers omit it. The all-error `error_id` envelope requested by PRO-31 needs implementation alignment.
- Migration `0001_init.sql` has no bank table. `DATA-009` and DEC-026 require a maintained bank-code table seeded from a current CBN/NIBSS list verified against an official source.
- Upload creation is multipart because FR-001 is a CSV upload; confirm the form field name and whether the accepted response should be `202` before implementing.
