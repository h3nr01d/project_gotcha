-- 0006: fix the search_path of the functions from 0001 and 0002 (PRO-20; NFR-002).
--
-- Supabase's security advisor flags these four as "Function Search Path Mutable"
-- (lint 0011): each resolves names through the caller's search_path. None runs as
-- SECURITY DEFINER and the browser roles cannot execute any of them (0001, 0002), so
-- the risk is low, but a fixed path removes the warning and the class of bug.
-- review_employee already sets it (0005).
--
-- Every body uses only built-ins and objects qualified with `public.`, so behaviour
-- does not change. Safe to run more than once. Execute grants are untouched.

alter function public.set_updated_at()                        set search_path = public, pg_temp;
alter function public.audit_log_append_only()                 set search_path = public, pg_temp;
alter function public.claim_upload(uuid, integer, integer)    set search_path = public, pg_temp;
alter function public.write_analysis_results(uuid, jsonb)     set search_path = public, pg_temp;
