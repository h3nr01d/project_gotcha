# Deploying Gotcha on free tiers

This guide deploys the whole stack from an empty account. It needs no other document. You will set up three services, in this order:

| Part | Host | Free-tier plan | Source |
|---|---|---|---|
| Database and sign-in | Supabase | Free project | `supabase/migrations/` |
| API | Render | Free web service (Docker) | `backend/` |
| Web app | Vercel | Hobby project | `frontend/` |

The hosts are those chosen in DEC-014 (Q-013). Allow about 45 minutes.

Before a pilot, check every **[ASSUMPTION]** marked below. Each is a host behaviour taken from the host's documentation, not tested here; the questions are Q-022 and Q-023 in `docs/open_questions.md`.

> **What you get.** Sign-in, payroll upload and analysis, results, case review, the approved/blocked payee list and the network graph (build steps P1–P5). Redeploys pick up new features with no extra setup, except new migrations (step 1.2).

## First deploy checklist

Tick these off in order. Each line points to the step that explains it. The whole run takes about 45 minutes.

**Supabase (section 1)**

- [ ] Create the project; note `SUPABASE_URL`, `ANON_KEY` and `SERVICE_KEY` (1.1).
- [ ] Run every file in `supabase/migrations/`, in filename order, starting with `0001_init.sql` (1.2).
- [ ] Fill the bank list (1.2, step 4).
- [ ] Run `supabase/checks/verify_deploy.sql`: only "first admin exists" should be `false` (1.2, step 5).
- [ ] Enable email sign-in, turn off sign-up, set the redirect URLs for `localhost` for now (1.3).
- [ ] Run `scripts/check_jwt_mode.py` (1.4).

**Render (section 2)**

- [ ] Create the web service from `backend/` with Docker on the free plan; note `API_URL` (2.1).
- [ ] Add the environment variables, with `MOCK_SQUAD=true` (2.2).
- [ ] `API_URL/api/health` reports `"database":"connected"` and `"squad_mode":"mock"` (2.3).

**Vercel (section 3)**

- [ ] Create the project from `frontend/` with the three `NEXT_PUBLIC_*` variables; note `SITE_URL` (3.1).
- [ ] Put `SITE_URL` into Supabase's URL settings and Render's `ALLOWED_ORIGINS` (3.2).

**Users (section 4)**

- [ ] Invite yourself and make yourself the first admin (4.1, 4.2).
- [ ] Run `verify_deploy.sql` again: every row `true` (4.2).
- [ ] Invite the rest of the team and grant each a role (4.3).

**Check (section 7)**

- [ ] Work through the list in section 7, including the sample upload.
- [ ] Record the result in `docs/QA_Log.md`: date, commit deployed, and which checks passed. Never record keys, emails or payroll rows.

## 0. Before you start

You need:

- accounts on GitHub (with access to this repository), Supabase, Render and Vercel;
- Python 3 on your machine, for one check script (step 1.4);
- a password manager or other safe place for two secrets: the Supabase **secret key** and, if used, the **JWT secret**.

Never paste a secret into a file in this repository, an issue, a pull request or a chat. Only the `NEXT_PUBLIC_*` values are public.

Fill in this table as you go; later steps refer to it.

| Name | Example | From step |
|---|---|---|
| `SUPABASE_URL` | `https://abcdefghijklmnop.supabase.co` | 1.1 |
| `ANON_KEY` | `sb_publishable_…` (public) | 1.1 |
| `SERVICE_KEY` | `sb_secret_…` (**secret**) | 1.1 |
| `API_URL` | `https://gotcha-api.onrender.com` | 2.1 |
| `SITE_URL` | `https://gotcha.vercel.app` | 3.1 |

## 1. Supabase

### 1.1 Create the project

1. In the Supabase dashboard, choose **New project**. Pick the free plan and the region closest to your users. Set a strong database password and store it; nothing in Gotcha uses it, but you need it for database admin.
2. When the project is ready, open **Project Settings → API Keys** (older dashboards: **Project Settings → API**) and copy:
   - the **Project URL** → `SUPABASE_URL`;
   - the **Publishable key** → `ANON_KEY`;
   - the **Secret key** → `SERVICE_KEY`. It bypasses every access rule. It goes only into the backend's environment on Render.

   Do not use the **Legacy API keys** tab: Supabase retires the old `anon` and `service_role` keys in early 2027. The publishable key replaces `anon` and the secret key replaces `service_role`; where this guide says "service-role key", it means the secret key. **[ASSUMPTION]** The backend's client library accepts the new secret key, but the stack has not yet run against a live project with these keys (Q-022).

### 1.2 Create the tables

1. Open **SQL Editor → New query**.
2. Paste the whole of `supabase/migrations/0001_init.sql` and choose **Run**. It should finish with "Success. No rows returned".
3. Repeat for every later file in `supabase/migrations/`, in filename order. Run each file once only; on a redeploy, run only the files added since.

Check: **Table Editor** lists `user_roles`, `uploads`, `employees`, `analysis_results`, `banks`, `payout_previews`, `payouts` and `audit_log`.

4. Fill the bank list. `banks` starts empty; until it is filled, every uploaded row gets an "unknown bank" warning and the bank list in the app is empty. Open a new query, paste the whole of `supabase/seed/banks.sql` and choose **Run**. It should return `32`. The file's header gives the source of each code. **[ASSUMPTION]** 17 codes come from the CBN's own table and 15 from third-party lists that agree; get them confirmed by the CBN, NIBSS or a bank before a pilot (Q-028). To add a bank it leaves out, run:

   ```sql
   insert into public.banks (code, name, aliases)
   values ('<BANK CODE>', '<Bank name>', '{"<other spelling used in payroll files>"}');
   ```

   Codes are stored upper-case. To retire a bank without breaking old uploads, set `active = false` instead of deleting it.

5. Check the database. Open a new query, paste the whole of `supabase/checks/verify_deploy.sql` and choose **Run**. The script only reads; it is safe to run at any time. It returns one row per check:

   | Check | Confirms |
   |---|---|
   | tables exist | every table from the migrations is there |
   | migration 0003 columns exist | 0003 ran |
   | backend functions exist | 0001, 0002 and 0004 ran |
   | backend can run its functions | the API may claim jobs, save results and record reviews |
   | browser cannot run backend functions | the browser roles cannot call them |
   | browser cannot read or write any table | the browser roles hold no rights on any table, including tables added later |
   | row-level security on, no policies | no table has been opened by a policy |
   | audit log is append-only | audit rows cannot be changed or deleted |
   | bank list filled | step 4 is done |
   | first admin exists | step 4.2 is done |
   | functions have a fixed search_path | 0006 ran; no function resolves names through the caller's search path |
   | backend can read and write its tables | 0007 ran; the API may use all 8 tables, and only read and add to the audit log |

   At this point every row should say `ok = true` except "first admin exists". For any other `false` row, `detail` says what is wrong and `fix` says what to do. A row whose fix starts "Do not deploy" means the browser could reach payroll data: stop and report it before going on.

The browser roles (`anon`, `authenticated`) have no access to any of these tables. All data goes through the backend, which uses the service-role key.

### 1.3 Configure sign-in

Gotcha signs users in with an emailed magic link.

1. **Authentication → Sign In / Providers → Email**: make sure Email is enabled.
2. **Authentication → Sign In / Providers**: turn **off** "Allow new users to sign up". Users are invited by an admin (step 4.2).

   **[ASSUMPTION]** Invite-only sign-in is the intended policy but is not yet confirmed (Q-021). The web app already sends magic links only to existing users.
3. **Authentication → URL Configuration**:
   - **Site URL**: `SITE_URL`. Until step 3 is done, use `http://localhost:3000`, then come back.
   - **Redirect URLs**: add `SITE_URL/auth/callback`, for example `https://gotcha.vercel.app/auth/callback`. For local development, also add `http://localhost:3000/auth/callback`.

   A sign-in link that lands on any other address is refused by Supabase.
4. **Email.** **[ASSUMPTION]** Supabase's built-in email service on the free plan sends only a few messages per hour, and only to members of your Supabase organisation. That is enough for a demo by the team. For a pilot with outside users, set up your own SMTP provider under **Authentication → Emails → SMTP Settings** (Q-022).

### 1.4 Check how tokens are signed

Run, from the repository root:

```bash
python3 scripts/check_jwt_mode.py https://<project-ref>.supabase.co
```

- **Asymmetric keys** (current default for new projects): nothing more to do. The backend checks tokens against the project's public key list.
- **Legacy HS256**: either switch the project to signing keys under **Project Settings → JWT Keys** and run the script again (recommended), or copy the legacy **JWT secret** from the same page for step 2.2.

## 2. Backend on Render

### 2.1 Create the web service

1. In Render, choose **New → Web Service** and connect this GitHub repository.
2. Settings:

   | Setting | Value |
   |---|---|
   | Name | e.g. `gotcha-api` (gives `https://gotcha-api.onrender.com`) |
   | Branch | `main` |
   | Root Directory | `backend` |
   | Language / Runtime | **Docker** |
   | Dockerfile Path | `./Dockerfile` (relative to the root directory) |
   | Instance Type | **Free** |
   | Health Check Path | `/` (under **Advanced**) |

   Use `/` and not `/api/health` as the health check: `/api/health` returns 503 whenever the database is unreachable, and Render would then keep restarting a service that is otherwise fine.

3. Note the service URL Render shows at the top of the page: that is `API_URL` (no trailing slash).

The image runs `uvicorn` on the port in the `PORT` variable, which Render sets itself. Do not add `PORT` yourself.

### 2.2 Environment variables

Under **Environment**, add the following. `backend/.env.example` describes each one.

| Key | Value | Notes |
|---|---|---|
| `ENVIRONMENT` | `production` | |
| `SUPABASE_URL` | `SUPABASE_URL` | no trailing slash |
| `SUPABASE_SERVICE_KEY` | `SERVICE_KEY` | **secret** |
| `SUPABASE_JWT_SECRET` | legacy JWT secret | **only** if step 1.4 reported HS256 and you did not switch; otherwise leave it out |
| `ALLOWED_ORIGINS` | `SITE_URL` | exact origin, no trailing slash, e.g. `https://gotcha.vercel.app`; comma-separate several. Until step 3 is done, use `http://localhost:3000` |
| `MOCK_SQUAD` | `true` | must stay `true`; see section 5 |
| `MAX_UPLOAD_MB` | `10` | optional; this is the default |

Leave out `SQUAD_API_KEY`, `SQUAD_BASE_URL`, `SQUAD_REF_PREFIX`, `SQUAD_WEBHOOK_SECRET`, `MAX_PAYOUT_TOTAL_NAIRA`, `JOB_LEASE_SECONDS` and `JOB_MAX_ATTEMPTS`: their defaults are correct.

### 2.3 Deploy and check

Choose **Create Web Service** (or **Manual Deploy → Deploy latest commit**). The first build takes a few minutes. Then:

```bash
curl https://gotcha-api.onrender.com/
# {"service":"gotcha-api","version":"…"}

curl https://gotcha-api.onrender.com/api/health
# {"status":"healthy","database":"connected","squad_mode":"mock",…}
```

If `/api/health` says `"database":"error"`, recheck `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` and that step 1.2 ran. The service logs show only the error type, never the key.

## 3. Frontend on Vercel

### 3.1 Create the project

1. In Vercel, choose **Add New → Project** and import this GitHub repository.
2. Settings:

   | Setting | Value |
   |---|---|
   | Framework Preset | Next.js (detected) |
   | Root Directory | `frontend` |
   | Build and install commands | leave the defaults |

3. Under **Environment Variables**, add (for Production, and for Preview if you use preview deployments):

   | Key | Value |
   |---|---|
   | `NEXT_PUBLIC_SUPABASE_URL` | `SUPABASE_URL` |
   | `NEXT_PUBLIC_SUPABASE_ANON_KEY` | `ANON_KEY` |
   | `NEXT_PUBLIC_API_URL` | `API_URL`, no trailing slash |

   Never add the service-role key or any other secret here: `NEXT_PUBLIC_*` values are built into the JavaScript every visitor downloads.

4. Choose **Deploy**. The production address shown afterwards (e.g. `https://gotcha.vercel.app`) is `SITE_URL`.

These values are fixed at build time. After changing any of them, redeploy (**Deployments → … → Redeploy**); a restart is not enough.

If every page sends you to `/login?reason=unconfigured`, the build ran without the two Supabase variables: add them and redeploy.

### 3.2 Point the other services at the site

Now that `SITE_URL` exists:

1. **Supabase → Authentication → URL Configuration**: set **Site URL** to `SITE_URL` and make sure `SITE_URL/auth/callback` is in **Redirect URLs** (step 1.3).
2. **Render → Environment**: set `ALLOWED_ORIGINS` to `SITE_URL`. Render redeploys on save.

**Preview deployments** have their own addresses, which are in neither list, so sign-in and API calls fail there. Test on the production address. To use previews, add each preview origin to `ALLOWED_ORIGINS` and its `/auth/callback` to Supabase's Redirect URLs.

## 4. Users and roles

Gotcha has three roles: `auditor`, `approver` and `admin`. A user may hold several. There is no hierarchy: `admin` does not imply the others. A signed-in user with no role can sign in but every API call returns 403.

Roles live in `public.user_roles`. Users cannot grant themselves roles: the table is closed to the browser and only the backend or the SQL Editor can write it. Until the admin endpoint exists, grant and revoke roles with the SQL below (FR-043).

### 4.1 Invite users

**Authentication → Users → Add user → Send invitation**, one email address at a time. The person receives an email, follows the link and is signed in.

### 4.2 Make the first admin

Invite yourself (4.1) and accept the invitation. Then, in the **SQL Editor**, replace the email address and run:

```sql
-- First admin. Run once. Replace the email address.
with target as (
  select id from auth.users where email = 'admin@example.org'
), granted as (
  insert into public.user_roles (user_id, role, granted_by)
  select id, r.role, null from target, (values ('admin'), ('approver'), ('auditor')) as r(role)
  on conflict do nothing
  returning user_id, role
)
insert into public.audit_log (actor_id, action, target_type, target_id, after)
select null, 'role.granted', 'user', user_id::text, jsonb_build_object('role', role, 'via', 'sql')
from granted;
```

It should report three rows inserted. If it reports none, the address does not match a user: check **Authentication → Users**. The first admin also gets `approver` and `auditor` so one person can try every screen; drop those you do not want with 4.4.

Now run `supabase/checks/verify_deploy.sql` again (step 1.2, step 5). Every row should say `ok = true`.

### 4.3 Grant a role

Set the email, the role (`auditor`, `approver` or `admin`) and your own email as the granter:

```sql
with target as (
  select id from auth.users where email = 'reviewer@example.org'
), granter as (
  select id from auth.users where email = 'admin@example.org'
), granted as (
  insert into public.user_roles (user_id, role, granted_by)
  select target.id, 'auditor', granter.id from target, granter
  on conflict do nothing
  returning user_id, role, granted_by
)
insert into public.audit_log (actor_id, action, target_type, target_id, after)
select granted_by, 'role.granted', 'user', user_id::text, jsonb_build_object('role', role, 'via', 'sql')
from granted;
```

### 4.4 Revoke a role

```sql
with target as (
  select id from auth.users where email = 'reviewer@example.org'
), granter as (
  select id from auth.users where email = 'admin@example.org'
), revoked as (
  delete from public.user_roles
  where user_id = (select id from target) and role = 'auditor'
  returning user_id, role
)
insert into public.audit_log (actor_id, action, target_type, target_id, before)
select (select id from granter), 'role.revoked', 'user', user_id::text, jsonb_build_object('role', role, 'via', 'sql')
from revoked;
```

To remove someone completely, delete the user under **Authentication → Users**; their roles go with them.

The backend caches each user's roles for about 60 seconds, so a change takes up to a minute to apply.

To list who holds which role:

```sql
select u.email, r.role, r.granted_at
from public.user_roles r join auth.users u on u.id = r.user_id
order by u.email, r.role;
```

## 5. Mock mode: keep it on

`MOCK_SQUAD=true` is the default and must stay that way. Gotcha does not move money in the MVP. It ends with an approved/blocked payee list that the client's own payroll system pays from (DEC-004, as revised in PR #16).

There is no supported live-payment setting to switch on. Leave `MOCK_SQUAD` at `true` and leave every `SQUAD_*` variable unset. `/api/health` reports `"squad_mode":"mock"`; if it ever says `"live"`, set `MOCK_SQUAD=true` on Render at once.

If payouts return in a later phase, they will come with their own decision record, sandbox-only testing and an update to this section.

## 6. Free-tier caveats

**Render: the API sleeps.** **[ASSUMPTION]** A free web service stops after about 15 minutes without traffic. The next request wakes it, which takes up to a minute or so. The web app's first call may then be slow or time out once; retrying works.

Before a demo, open `API_URL/` a couple of minutes ahead to wake it. Analysis jobs are stored in the database with a lease (DEC-006), so a job interrupted by sleep is picked up again rather than lost.

**Render: one instance, limits in memory.** Upload and other rate limits (5 uploads per user per minute, NFR-011) and the role cache are held in the server's memory. A restart or sleep resets them, and they are not shared between instances. Keep the service at **one instance**; do not scale it out without moving the limits to a shared store.

**Render: free build minutes and hours.** **[ASSUMPTION]** Free services have a monthly limit on running hours and build minutes. One always-awake service fits; several may not.

**Supabase: projects pause.** **[ASSUMPTION]** A free project with no activity for about a week is paused. Restore it from the dashboard: data is kept, but the app is down until you do. For a pilot, use the project at least weekly or move to a paid plan.

**Supabase: storage and email.** The free plan's database size is limited. Uploaded payroll rows count towards it, so delete old test uploads. Built-in email is limited too (step 1.3).

**Vercel Hobby: personal use only.** **[ASSUMPTION]** Vercel's Hobby plan is for non-commercial use. A pilot for a paying client may need the Pro plan, or a move to Netlify's free tier. Settle this before the pilot (Q-023).

**Upload size.** Uploads above `MAX_UPLOAD_MB` (10 MB) are refused. Raising it uses more memory on a small free instance.

## 7. Check the deployment

Work through this list after the first deploy and after any settings change.

- [ ] `API_URL/` returns `{"service":"gotcha-api",…}`.
- [ ] `API_URL/api/health` returns `"status":"healthy"`, `"database":"connected"` and `"squad_mode":"mock"`.
- [ ] `SITE_URL` redirects to `/login`.
- [ ] Signing in with an invited email sends a link. The link returns to `SITE_URL` and shows the app with the sidebar.
- [ ] Signing in with an address that has not been invited shows the same "check your email" message, but no email arrives. (The page does not reveal which addresses have accounts.)
- [ ] Signing out returns to `/login`.
- [ ] The browser's developer tools (Network tab) show no requests to `…supabase.co/rest/v1/`: the browser talks to Supabase for sign-in only.
- [ ] `supabase/checks/verify_deploy.sql` returns `ok = true` on every row.
- [ ] A user with no role sees a permission error on data pages, not data.

Then run one synthetic payroll through, signed in as a user with the `auditor` and `approver` roles. Use `sample_data/payroll_100.csv`: it is generated, not real, so it is safe to upload. Never use a real payroll file for this check.

- [ ] **Upload.** On **Uploads**, upload the file with any pay period. It appears in the list and reaches **Completed** within a minute (longer if the API was asleep).
- [ ] **Results.** The results page shows totals, the department chart and the annual exposure per risk class.
- [ ] **Cases.** The cases list shows flagged records. Open one: it lists the rules that fired and the evidence.
- [ ] **Masking.** No page shows a full bank account number; accounts appear as `******1234`.
- [ ] **Review.** Clear one case with a note. Reload the page: the decision and the history entry are still there.
- [ ] **Payee list.** On the results page, the approved count has gone up by one. Download the payee list: the cleared record is marked approved and its account is masked.
- [ ] **Network.** Open the network page for the upload. It shows at least one group of records sharing an account, with masked labels; clicking a record opens its case.
- [ ] Finally, run the end-to-end script in `docs/test_plan.md` §6 on the deployed stack. Most of it is automated: sign in to the web app as an auditor and as an approver, copy each one's token (the script's docstring says how), and run `python3 scripts/e2e_check.py API_URL`. Then do the steps it lists as left to do by hand.

To remove the test data afterwards, delete the upload's rows in the SQL Editor (`delete from public.uploads where id = '<upload id>'`; its employees and results go with it). Audit log entries stay: they are append-only by design.

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Every page goes to `/login?reason=unconfigured` | Vercel build lacks the Supabase variables | Add them (3.1) and redeploy |
| Magic link opens a Supabase error, or `localhost` | `SITE_URL/auth/callback` missing from Redirect URLs, or Site URL wrong | Fix in Supabase (1.3, 3.2) |
| No sign-in email arrives | Address not invited, sign-up off, or built-in email limit reached | Invite the user (4.1); check **Authentication → Logs**; set up SMTP (1.3) |
| Browser console shows a CORS error | `ALLOWED_ORIGINS` does not match the site's origin exactly | Set it to `SITE_URL`, no trailing slash (3.2) |
| Signed in, then sent straight back to `/login` | The API rejects the token: HS256 project without `SUPABASE_JWT_SECRET` | Rerun step 1.4 and follow its advice |
| Data pages say you lack permission | The user has no role | Grant one (4.3); wait a minute |
| `/api/health` returns 503 | Database unreachable: wrong URL or key, migration not run (if `verify_deploy.sql` says "not granted", run 0007), or project paused | Check 1.2 and 2.2; restore the project in Supabase |
| First request after a while fails or is slow | Render free service was asleep | Retry; wake it before demos (section 6) |

## 9. Updating and secrets

- **New code.** Merging to `main` redeploys both Render and Vercel automatically. If the merge adds a file to `supabase/migrations/`, run it (1.2) **before** merging, so the new code does not meet an old schema.
- **New settings.** Compare `backend/.env.example` and `frontend/.env.example` with the host settings after each release.
- **Rotating a secret.** If the service-role key or JWT secret may have leaked, rotate it in Supabase (**Project Settings → API Keys** or **JWT Keys**), then update Render. Rotating the JWT secret signs every user out.
