# Gotcha

**Gotcha catches ghost workers before payroll is paid.** A payroll office uploads its monthly payroll file. Gotcha checks every employee against clear, explainable rules, puts each flagged case in front of a human reviewer, and produces an approved/blocked payee list that the organisation's existing payroll system pays from. Gotcha never moves money.

Ghost workers are people on a payroll who have left, retired, died or never existed, often paid into a bank account that collects several salaries. Our first market is Nigerian federal and state ministries, departments and agencies. The product works on any payroll export.

"Gotcha" is a working name.

## How it works

1. **Upload** the month's payroll CSV.
2. **Detect.** Every record is scored against rules such as:
   - no biometric enrolment but near-perfect attendance;
   - one biometric ID on several records;
   - a salary far outside the expected range;
   - one bank account receiving five or more salaries.

   Weights and thresholds are set per deployment.
3. **Explain.** Each flag states the rule that fired and its evidence, for example *"Bank account receives 7 salaries (Account \*\*\*\*\*\*4821 linked to 7 employees)"*. Bank account numbers are always masked.
4. **Review.** A person clears, confirms or escalates each flagged case with a note. Every decision is written to an append-only audit log.
5. **Export** the approved/blocked payee list for the payroll system.

## Try the proof of concept

The detection engine runs on its own with plain Python 3.9 or later; nothing to install:

```bash
git clone https://github.com/h3nr01d/project_gotcha.git
cd project_gotcha
python3 scripts/demo_detection.py
```

It generates a synthetic payroll of 10,000 employees with seeded ghost workers, runs the rules and reports:
- how many records were flagged;
- precision and recall against the known answers;
- which kinds of fraud the rules catch and which they miss;
- example flags with their explanations.

Options:
- `--rows 50000` for a bigger payroll;
- `--csv sample_data/payroll_100.csv` for a file;
- `--json results.json` to save the results.

Results on the default sample (seed 42, as of 2026-12-01):

| | Flagged | Precision | Recall |
|---|---|---|---|
| Any risk (HIGH_RISK or REVIEW_REQUIRED) | 826 of 10,000 | 82.8% | 80.9% of 845 seeded ghosts |
| HIGH_RISK only | 449 | 97.3% | 51.7% |

10,000 employees are analysed in under 0.1 s, and 50,000 in under half a second, on a laptop.

The data is **synthetic and the thresholds are illustrative**: these numbers show the engine works as designed, not how it will perform on a real payroll. The generator also seeds fraud the rules can't see yet (ghosts with ordinary attendance, small shared accounts) and genuine staff who look suspicious (well-paid senior staff). The report shows both, so the gaps are visible rather than hidden.

## Status

Early product, built by two founders. Every change goes through a pull request with CI (tests, lint, secret scan, frontend build).

| Area | State |
|---|---|
| Detection engine (rules, scoring, summary) and the proof-of-concept script | Built, tested |
| Sign-in (invite-only magic link), roles, rate limits, account masking | Built, tested |
| Web app shell, API client, results and cases screens | Built (results and cases in review) |
| Database schema with locked-down access and an append-only audit log | Built |
| Docker image, CI, deployment guide ([DEPLOY.md](DEPLOY.md)) | Built |
| CSV upload and parsing, background analysis jobs, data API | In progress |
| Case review actions, network graph, payee-list export | Next |
| Pilot with a first payroll office | Planned |

Requirements, decisions and the QA log are in [`docs/`](docs/). Start with [`docs/README.md`](docs/README.md).

## Development

FastAPI + Supabase backend, Next.js 16 frontend.

### Layout

```
backend/            FastAPI app (app/), tests/, Dockerfile
frontend/           Next.js 16 web app (src/)
supabase/migrations SQL schema
scripts/            maintenance helpers
docs/               requirements, decisions, plan, QA log
resource/           generated BRD.pdf, slides and requirement summaries
```

### Prerequisites

- Python 3.12 (the backend targets 3.12, DEC-021)
- Node.js 22 and npm (what CI uses)
- A Supabase project with the schema applied: see "Database" below, or DEPLOY.md step 1

### Backend, local

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env        # fill in SUPABASE_URL and SUPABASE_SERVICE_KEY
.venv/bin/pytest
.venv/bin/uvicorn app.main:app --reload
curl localhost:8000/api/health
```

Lint, as CI runs it: `.venv/bin/ruff check . && .venv/bin/ruff format --check .`

Keep `MOCK_SQUAD=true` in `.env`. `ALLOWED_ORIGINS` defaults to `http://localhost:3000`, which matches the frontend below.

Docker (optional): `docker build -t gotcha-api backend`, then `docker run --env-file backend/.env -p 8000:8000 gotcha-api`.

### Frontend, local

```bash
cd frontend
npm ci
cp .env.example .env.local  # fill in the Supabase URL and publishable key
npm run dev                 # http://localhost:3000
npm test                    # unit and component tests (vitest)
npm run lint
npm run build
```

Sign-in needs `http://localhost:3000/auth/callback` in the Supabase project's Redirect URLs, and a user invited under Authentication → Users with a role in `user_roles` (DEPLOY.md section 4). Without the Supabase variables every page redirects to `/login?reason=unconfigured`. See `frontend/README.md` for details.

### Database

Apply `supabase/migrations/0001_init.sql` to your Supabase project (SQL editor, or `supabase db push` with the CLI).

The browser roles (`anon`, `authenticated`) have no access to any table: the backend uses the service-role key, and the frontend uses Supabase only for sign-in. `audit_log` rejects updates and deletes.

### Token verification mode

Supabase projects sign access tokens either with asymmetric signing keys (current default) or a legacy shared HS256 secret. Check yours:

```bash
python3 scripts/check_jwt_mode.py https://<project-ref>.supabase.co
```

- **Asymmetric**: nothing to set; the backend verifies tokens against the project's public JWKS.
- **Legacy HS256**: set `SUPABASE_JWT_SECRET` in `backend/.env`, or migrate under Dashboard → Project Settings → JWT Keys.
