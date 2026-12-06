# Architecture

Target MVP architecture (P1–P5 and P7; P6 payouts deferred), with P8 extensions marked. Diagrams use Mermaid; GitHub and VS Code render them. Decisions are in `decisions.md`; module layout is in `implementation_plan.md` §3.

## 1. System context

```mermaid
flowchart LR
    PO[Payroll Officer] -->|upload payroll CSV| G
    AU[Auditor / Investigator] -->|review flagged cases| G
    AP[Approver] -->|review escalated cases| G
    AD[Admin] -->|grant roles| G
    HR[HR Officer] -.->|HR master, attendance P8| G
    G[Gotcha]
    G -->|approved / blocked payee list| PO
    G -->|sign-in| SA[(Supabase Auth)]
    G -->|data| DB[(Supabase Postgres)]
```

## 2. Containers

```mermaid
flowchart TB
    subgraph Browser
      FE[Next.js 16 app<br/>login, upload, results, cases, export]
    end
    subgraph Backend[FastAPI service]
      API[api/*<br/>auth, roles, rate limits]
      DOM[domain/*<br/>parsing, detection, network, masking<br/>pure functions]
      JOB[services/jobs<br/>enqueue, run_analysis, recover]
      AUD[services/audit]
      REPO[db/repository]
    end
    subgraph Supabase
      AUTH[Auth + JWKS]
      PG[(Postgres<br/>RLS on, no browser grants)]
    end
    FE -->|magic-link sign-in| AUTH
    FE -->|HTTPS + bearer token| API
    API -->|verify token via JWKS| AUTH
    API --> DOM
    API --> JOB
    API --> AUD
    JOB --> DOM
    JOB --> REPO
    AUD --> REPO
    REPO -->|service-role key| PG
```

Key properties:

- The browser never touches tables (DEC-007).
- Detection code has no I/O, so it is unit-testable and deterministic (FR-015).
- Job state lives in Postgres, not in process memory (DEC-006).

## 3. Upload and analysis flow

```mermaid
sequenceDiagram
    actor PO as Payroll Officer
    participant FE as Frontend
    participant API as Backend API
    participant DB as Postgres
    participant JOB as Job runner
    PO->>FE: choose CSV
    FE->>API: POST /api/uploads (bearer)
    API->>API: stream with size cap, parse, validate (row numbers only)
    API->>DB: insert uploads (queued) + employees in chunks
    API->>DB: audit upload.created
    API->>JOB: enqueue(upload_id)
    API-->>FE: 202 {upload_id, status: queued}
    JOB->>DB: claim_upload() sets processing, attempts+1, lease
    JOB->>DB: read employees
    JOB->>JOB: detection(rows, RuleConfig, as_of)
    JOB->>DB: upsert scores (chunked) + analysis_results (unique upload_id)
    JOB->>DB: status completed
    loop every 2 s
      FE->>API: GET /api/uploads/{id}
      API->>DB: re-queue if lease expired (recovery)
      API-->>FE: status
    end
    FE->>API: GET /api/analysis/{id}, /api/employees?...
```

## 4. Job states

```mermaid
stateDiagram-v2
    [*] --> queued: upload stored
    queued --> processing: claim_upload()
    processing --> completed: results written
    processing --> processing: lease expired, re-claimed (attempts < max)
    processing --> failed: attempts = JOB_MAX_ATTEMPTS
    queued --> failed: attempts = JOB_MAX_ATTEMPTS
    completed --> [*]
    failed --> [*]
```

## 5. Review workflow

```mermaid
stateDiagram-v2
    [*] --> OPEN: flagged by detection
    OPEN --> CONFIRMED_GHOST: auditor + note
    OPEN --> CLEARED: auditor + note
    OPEN --> ESCALATED: auditor + note
    ESCALATED --> CONFIRMED_GHOST
    ESCALATED --> CLEARED
    CLEARED --> OPEN: reopened (audited)
    CONFIRMED_GHOST --> OPEN: reopened (audited)
```

Every transition writes `employee.reviewed` to `audit_log`. ESCALATED cases route to an approver and require a note (DEC-027).

## 6. Deferred payout flow (future sandbox only; not MVP)

```mermaid
sequenceDiagram
    actor AP as Approver
    participant API as Backend
    participant DB as Postgres
    participant SQ as Squad
    AP->>API: POST /payouts/{upload}/preview
    API->>DB: eligible = VERIFIED or CLEARED, not yet paid
    API->>DB: insert payout_previews (ids, total, hash, expires +15 min)
    API-->>AP: count, total, issues, mode (mock/live)
    AP->>API: POST /payouts/{upload}/execute {preview_id, hash}
    API->>API: guards: unexpired, unconsumed, hash, executor is not uploader or clearer, total within cap
    API->>DB: insert payouts (pending, deterministic reference), mark preview consumed
    API->>SQ: transfer (only if MOCK_SQUAD=false)
    SQ-->>API: result or 424
    API->>DB: update status, audit payout.executed
    SQ-->>API: webhook (signed) later
    API->>DB: update status, audit payout.status_changed
```

## 7. Data flow and trust boundaries

| Data | Where it lives | Who sees it | Protection |
|---|---|---|---|
| Payroll rows (names, salaries, accounts) | `employees` | Backend only; UI via API with masking | RLS lockdown, roles, masking (NFR-002, NFR-003) |
| Full account numbers | `employees.bank_account` | Backend processing only | DEC-011 |
| Tokens | Browser memory / Supabase session | User | JWKS verification (DEC-008) |
| Future sandbox Squad key, service-role key | Backend env | Backend | Never in repo (NFR-018) |
| Logs | Host log stream | Team | ids, row numbers, counts only (NFR-004) |
| Audit log | `audit_log` | Admin, auditor (viewer P9) | Append-only, masked (DEC-012) |

## 8. Deployment (P7, free tier)

```mermaid
flowchart LR
    U[User browser] --> V[Vercel or Netlify<br/>Next.js]
    V --> B[Render<br/>FastAPI container]
    B --> S[(Supabase free<br/>Postgres + Auth)]
```

Free-tier caveats:

- Render free instances sleep.
- Supabase free projects have storage and activity limits.

Lease-based recovery covers interrupted jobs (RISK-007). Render is the selected backend host (DEC-014).

## 9. P8 extension (Proposed)

The new inputs (HR master, attendance and salary scales) follow the same pattern: upload, then parse, store, enqueue, detect. Detection receives a context object (`payroll rows + optional hr + attendance + previous period`) and runs only the rules whose inputs are present (DEC-017). Monthly pay period is an MVP upload field (DEC-026).
