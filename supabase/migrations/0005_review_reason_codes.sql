-- 0005: a fixed reason code on every review decision (PRO-53, FR-024, FR-061; DEC-034 Proposed).
--
-- Reviewers pick a reason from a fixed list as well as the status, so outcomes can be
-- counted per rule (FR-061) and used as labels later (DEC-033). Codes hold no personal
-- data. A reopened (OPEN) case has no reason. Keep the list in step with
-- backend/app/services/review.py REASON_CODES.

alter table public.employees add column review_reason text;

alter table public.employees
  add constraint employees_review_reason_matches_status check (
    (review_status = 'OPEN' and review_reason is null)
    or (review_status = 'CONFIRMED_GHOST' and coalesce(review_reason, '') in (
          'PERSON_DOES_NOT_EXIST', 'LEFT_STILL_PAID', 'DECEASED_STILL_PAID',
          'DUPLICATE_EMPLOYEE', 'PAID_TO_OTHERS_ACCOUNT'))
    or (review_status = 'CLEARED' and coalesce(review_reason, '') in (
          'VERIFIED_IN_PERSON', 'CONFIRMED_BY_HR', 'LEGITIMATE_SHARED_ACCOUNT',
          'DATA_ERROR_CORRECTED', 'KNOWN_EXCEPTION'))
    or (review_status = 'ESCALATED' and coalesce(review_reason, '') in (
          'NEEDS_HR_CONFIRMATION', 'NEEDS_PHYSICAL_VERIFICATION', 'POSSIBLE_INSIDER_INVOLVEMENT'))
  ) not valid;
-- coalesce: a CHECK that evaluates to NULL passes, so a missing reason must compare as ''.
-- `not valid`: decisions made before this migration have no reason code. New and changed
-- rows are checked; run `alter table ... validate constraint` once old decisions are reopened.

drop function public.review_employee(uuid, text, text, text, uuid, timestamptz, jsonb, jsonb);

create function public.review_employee(
  p_employee_id  uuid,
  p_expected     text,
  p_status       text,
  p_reason       text,
  p_note         text,
  p_reviewer     uuid,
  p_reviewed_at  timestamptz,
  p_audit_before jsonb,
  p_audit_after  jsonb
)
returns boolean
language plpgsql
set search_path = public, pg_temp
as $$
begin
  update public.employees
     set review_status = p_status,
         review_reason = p_reason,
         review_note   = p_note,
         reviewed_by   = p_reviewer,
         reviewed_at   = p_reviewed_at
   where id = p_employee_id
     and review_status = p_expected;

  if not found then
    return false;
  end if;

  insert into public.audit_log (actor_id, action, target_type, target_id, before, after)
  values (p_reviewer, 'employee.reviewed', 'employee', p_employee_id::text, p_audit_before, p_audit_after);

  return true;
end;
$$;

revoke execute on function public.review_employee(uuid, text, text, text, text, uuid, timestamptz, jsonb, jsonb)
  from public, anon, authenticated;
grant execute on function public.review_employee(uuid, text, text, text, text, uuid, timestamptz, jsonb, jsonb)
  to service_role;
