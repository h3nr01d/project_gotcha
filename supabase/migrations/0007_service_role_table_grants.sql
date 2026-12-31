-- 0007: give the backend's role its table rights explicitly (PRO-20; NFR-001, NFR-002, NFR-005).
--
-- 0001 to 0005 relied on Supabase's default privileges to give service_role access to new
-- tables. Supabase has stopped granting those by default
-- (https://supabase.com/changelog/45329-breaking-change-tables-not-exposed-to-data-and-graphql-api-automatically),
-- so a project without them creates all 8 tables but refuses the backend every one of them
-- ("permission denied for table ..."), as our Supabase project did on 2026-12-31.
--
-- Only service_role is named: the browser roles still hold no rights on any table. The
-- audit log gets read and insert only, so it stays append-only (0001). Function rights are
-- already granted by the migrations that define them. Safe to run more than once, and on a
-- project that already has the rights.

grant usage on schema public to service_role;

grant select, insert, update, delete on
  public.user_roles,
  public.uploads,
  public.employees,
  public.analysis_results,
  public.payout_previews,
  public.payouts,
  public.banks
to service_role;

grant select, insert on public.audit_log to service_role;
