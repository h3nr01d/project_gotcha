# project_gotcha

Payroll fraud auditor: upload a payroll CSV, score every employee against fraud rules, review flagged cases, and pay verified staff through Squad with maker-checker approval. FastAPI + Supabase backend, Next.js frontend.

Work in progress: the backend serves health checks only so far; detection, uploads and reviews arrive in build steps P2–P5 (`docs/implementation_plan.md`).

To deploy to free-tier hosts (Supabase, Render, Vercel), follow [DEPLOY.md](DEPLOY.md).

## Layout

```
backend/            FastAPI app (app/), tests/, Dockerfile
frontend/           Next.js 16 web app (src/)
supabase/migrations SQL schema
scripts/            maintenance helpers
docs/               requirements, decisions, plan, QA log
resource/           generated BRD.pdf, slides and requirement summaries
```

## Prerequisites

- Python 3.12 (the backend targets 3.12, DEC-021)
- Node.js 22 and npm (what CI uses)
- A Supabase project with the schema applied: see "Database" below, or DEPLOY.md step 1

## Backend, local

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

## Frontend, local

```bash
cd frontend
npm ci
cp .env.example .env.local  # fill in the Supabase URL and anon key
npm run dev                 # http://localhost:3000
npm test                    # unit and component tests (vitest)
npm run lint
npm run build
```

Sign-in needs `http://localhost:3000/auth/callback` in the Supabase project's Redirect URLs, and a user invited under Authentication → Users with a role in `user_roles` (DEPLOY.md section 4). Without the Supabase variables every page redirects to `/login?reason=unconfigured`. See `frontend/README.md` for details.

## Database

Apply `supabase/migrations/0001_init.sql` to your Supabase project (SQL editor, or `supabase db push` with the CLI).

The browser roles (`anon`, `authenticated`) have no access to any table: the backend uses the service-role key, and the frontend uses Supabase only for sign-in. `audit_log` rejects updates and deletes.

## Token verification mode

Supabase projects sign access tokens either with asymmetric signing keys (current default) or a legacy shared HS256 secret. Check yours:

```bash
python3 scripts/check_jwt_mode.py https://<project-ref>.supabase.co
```

- **Asymmetric**: nothing to set; the backend verifies tokens against the project's public JWKS.
- **Legacy HS256**: set `SUPABASE_JWT_SECRET` in `backend/.env`, or migrate under Dashboard → Project Settings → JWT Keys.
