"use client";

import { useId, useRef, useState } from "react";

import { ReviewBadge } from "@/components/data/badges";
import { ErrorState, LoadingState } from "@/components/data/states";
import { Button } from "@/components/ui/button";
import type { Employee, Me, ReasonCodes, ReviewEntry, ReviewStatus } from "@/lib/api-types";
import { ApiError, api, errorMessage } from "@/lib/api";
import { SessionExpiredError } from "@/lib/backend";
import { REVIEW_STATUSES, maskAccountsInText } from "@/lib/fraud";
import {
  NOTE_MAX,
  REVIEW_ACTIONS,
  allowedActions,
  formatWhen,
  noActionsReason,
  noteProblem,
  reasonLabel,
  reasonProblem,
  reasonsFor,
  reviewerLabel,
} from "@/lib/review";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

type Props = {
  employee: Employee;
  /** The saved record from the server, so the page shows it without a refetch. */
  onSaved: (updated: Employee) => void;
  /** Fetch the case again (after someone else changed it). */
  onReload: () => void;
};

type Codes = {
  data?: ReasonCodes["statuses"];
  error?: unknown;
  reload: () => void;
};

/**
 * Review a case (PRO-40; FR-024, FR-044, DEC-027). Buttons come from `/api/me`, so a user
 * only sees the changes their role allows; the backend checks every change again.
 * Each decision except a reopen needs a reason from the fixed list (PRO-53).
 * The status the reviewer saw is sent as `expected_status`, so a stale screen cannot
 * overwrite someone else's decision. Notes are shown masked (NFR-003).
 */
export function ReviewPanel({ employee: e, onSaved, onReload }: Props) {
  const me = useApi("me", () => api.getMe());
  const history = useApi(`reviews:${e.id}`, () => api.listReviews(e.id), { keepPrevious: true });
  const reasons = useApi("reason-codes", () => api.getReasonCodes());
  const codes: Codes = { data: reasons.data, error: reasons.error, reload: reasons.reload };

  return (
    <section aria-labelledby="review-title" className="space-y-4 rounded-xl border border-app-border bg-white/[0.02] p-4">
      <h2 id="review-title" className="text-lg font-semibold text-white">
        Review
      </h2>
      <CurrentDecision employee={e} meId={me.data?.id} codes={codes.data} />
      {me.error ? (
        <ErrorState error={me.error} onRetry={me.reload} />
      ) : me.data ? (
        <ReviewActions
          key={`${e.id}:${e.review_status}`}
          employee={e}
          me={me.data}
          codes={codes}
          onSaved={(updated) => {
            onSaved(updated);
            history.reload();
          }}
          onReload={onReload}
        />
      ) : (
        <p role="status" className="text-sm text-app-muted">
          Checking what you can do…
        </p>
      )}
      <History
        entries={history.data}
        error={history.error}
        loading={history.loading}
        onRetry={history.reload}
        meId={me.data?.id}
        codes={codes.data}
      />
    </section>
  );
}

function CurrentDecision({
  employee: e,
  meId,
  codes,
}: {
  employee: Employee;
  meId?: string;
  codes?: ReasonCodes["statuses"];
}) {
  if (!e.reviewed_at) {
    return (
      <p className="text-sm text-app-muted">
        <ReviewBadge value={e.review_status} /> Not reviewed yet.
      </p>
    );
  }
  return (
    <div className="space-y-1 text-sm">
      <p className="flex flex-wrap items-center gap-2 text-app-muted">
        <ReviewBadge value={e.review_status} />
        <span>
          by <span className="text-white">{reviewerLabel(e.reviewed_by, meId)}</span> on{" "}
          <time dateTime={e.reviewed_at} className="text-white">
            {formatWhen(e.reviewed_at)}
          </time>
        </span>
      </p>
      {e.review_reason && (
        <p className="text-app-muted">
          Reason: <span className="text-white">{reasonLabel(codes, e.review_reason)}</span>
        </p>
      )}
      {e.review_note && (
        <p className="text-app-muted">
          Note: <span className="whitespace-pre-line text-white">{maskAccountsInText(e.review_note)}</span>
        </p>
      )}
    </div>
  );
}

function ReviewActions({ employee: e, me, codes, onSaved, onReload }: Props & { me: Me; codes: Codes }) {
  const actions = allowedActions(me, e.review_status);
  const [target, setTarget] = useState<ReviewStatus | null>(null);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false);
  const noteId = useId();
  const reasonId = useId();
  const reasons = target ? reasonsFor(codes.data, target) : [];
  // Until the list has loaded we cannot tell which decisions need a reason, so nothing is sent.
  const codesReady = codes.data !== undefined;

  if (actions.length === 0) {
    return <p className="text-sm text-app-muted">{noActionsReason(me, e.review_status)}</p>;
  }

  function choose(status: ReviewStatus) {
    if (status !== target) setReason(""); // each decision has its own reasons
    setTarget(status);
    setError(null);
    setNoteError(null);
    setReasonError(null);
  }

  function cancel() {
    setTarget(null);
    setReason("");
    setNote("");
    setError(null);
    setNoteError(null);
    setReasonError(null);
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    if (!target || !codesReady || sendingRef.current) return;
    const badReason = reasonProblem(reasons, reason);
    const badNote = noteProblem(note);
    setReasonError(badReason);
    setNoteError(badNote);
    if (badReason || badNote) return;

    sendingRef.current = true;
    setSending(true);
    setError(null);
    try {
      const updated = await api.reviewEmployee(e.id, {
        status: target,
        expected_status: e.review_status,
        ...(reasons.length > 0 ? { reason_code: reason } : {}),
        note: note.trim(),
      });
      onSaved(updated); // remounts this component (new key), which clears the form
    } catch (err) {
      if (!(err instanceof SessionExpiredError)) setError(err);
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  return (
    <div className="space-y-3">
      <div role="group" aria-label="Review decision" className="flex flex-wrap gap-2">
        {actions.map((s) => (
          <Button
            key={s}
            type="button"
            variant={target === s ? "default" : "outline"}
            aria-pressed={target === s}
            disabled={sending}
            onClick={() => choose(s)}
          >
            {REVIEW_ACTIONS[s].label}
          </Button>
        ))}
      </div>

      {target && (
        <form onSubmit={submit} noValidate className="space-y-2">
          <p className="text-sm text-app-muted">{REVIEW_ACTIONS[target].hint}</p>
          {codes.error ? (
            <div className="space-y-2">
              <p role="alert" className="text-sm text-app-danger">
                The list of reasons could not be loaded, so the decision cannot be saved yet.
              </p>
              <Button type="button" variant="outline" size="sm" onClick={codes.reload}>
                Try again
              </Button>
            </div>
          ) : !codesReady ? (
            <p role="status" className="text-sm text-app-muted">
              Loading reasons…
            </p>
          ) : (
            reasons.length > 0 && (
              <div className="space-y-1">
                <label htmlFor={reasonId} className="block text-sm font-medium text-white">
                  Reason (required)
                </label>
                <select
                  id={reasonId}
                  value={reason}
                  onChange={(ev) => {
                    setReason(ev.target.value);
                    setReasonError(null);
                  }}
                  aria-invalid={reasonError ? true : undefined}
                  aria-describedby={reasonError ? `${reasonId}-error` : undefined}
                  disabled={sending}
                  className={cn(
                    "h-9 w-full rounded-lg border border-app-border bg-app-bg px-2 text-sm text-white sm:max-w-md",
                    "focus-visible:outline-2 focus-visible:outline-app-accent",
                    "disabled:cursor-not-allowed disabled:opacity-50",
                  )}
                >
                  <option value="">Choose a reason…</option>
                  {reasons.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.label}
                    </option>
                  ))}
                </select>
                {reasonError && (
                  <p id={`${reasonId}-error`} className="text-xs text-app-danger">
                    {reasonError}
                  </p>
                )}
              </div>
            )
          )}
          <label htmlFor={noteId} className="block text-sm font-medium text-white">
            Note (required)
          </label>
          <textarea
            id={noteId}
            value={note}
            onChange={(ev) => setNote(ev.target.value)}
            rows={3}
            maxLength={NOTE_MAX}
            aria-invalid={noteError ? true : undefined}
            aria-describedby={`${noteId}-help`}
            disabled={sending}
            className={cn(
              "flex w-full rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm text-white",
              "placeholder:text-app-muted outline-none transition-colors",
              "focus-visible:border-app-accent focus-visible:ring-2 focus-visible:ring-app-accent/60",
              "disabled:cursor-not-allowed disabled:opacity-50",
            )}
            placeholder="What did you check, and what did you find?"
          />
          <p id={`${noteId}-help`} className={cn("text-xs", noteError ? "text-app-danger" : "text-app-muted")}>
            {noteError ?? `${note.length.toLocaleString("en-GB")} / ${NOTE_MAX.toLocaleString("en-GB")}. Account numbers are masked when saved.`}
          </p>
          {error !== null && <SaveError error={error} onReload={onReload} />}
          <div className="flex gap-2">
            <Button type="submit" disabled={sending || !codesReady}>
              {sending ? "Saving…" : `Save: ${REVIEW_STATUSES[target]}`}
            </Button>
            <Button type="button" variant="ghost" disabled={sending} onClick={cancel}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

function SaveError({ error, onReload }: { error: unknown; onReload: () => void }) {
  const status = error instanceof ApiError ? error.status : 0;
  if (status === 409) {
    return (
      <div role="alert" className="space-y-2 rounded-lg border border-amber-300/30 bg-amber-400/10 p-3 text-sm text-amber-200">
        <p>This case changed after you opened it, so your decision was not saved. Reload to see the latest decision.</p>
        <Button type="button" variant="outline" size="sm" onClick={onReload}>
          Reload case
        </Button>
      </div>
    );
  }
  const problem = error instanceof ApiError ? error.fieldErrors[0] : undefined;
  const what = problem?.loc?.includes("reason_code") ? "reason" : "note";
  return (
    <p role="alert" className="text-sm text-app-danger">
      {status === 422 && problem?.msg ? `The ${what} was not accepted: ${problem.msg}.` : errorMessage(error)}
    </p>
  );
}

function History({
  entries,
  error,
  loading,
  onRetry,
  meId,
  codes,
}: {
  entries?: ReviewEntry[];
  error?: unknown;
  loading: boolean;
  onRetry: () => void;
  meId?: string;
  codes?: ReasonCodes["statuses"];
}) {
  return (
    <div className="space-y-2 border-t border-app-border pt-4">
      <h3 className="text-sm font-medium text-white">History</h3>
      {error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : loading || !entries ? (
        <LoadingState label="Loading review history…" rows={2} />
      ) : entries.length === 0 ? (
        <p className="text-sm text-app-muted">No review decisions yet.</p>
      ) : (
        <ol aria-label="Review history" className="space-y-3">
          {entries.map((h, i) => (
            <li key={`${h.reviewed_at ?? ""}-${i}`} className="text-sm">
              <p className="flex flex-wrap items-center gap-2 text-app-muted">
                {h.from_status && <ReviewBadge value={h.from_status} />}
                <span aria-label="to">→</span>
                {h.to_status && <ReviewBadge value={h.to_status} />}
                <span>
                  {reviewerLabel(h.reviewed_by, meId)} ·{" "}
                  {h.reviewed_at ? <time dateTime={h.reviewed_at}>{formatWhen(h.reviewed_at)}</time> : "—"}
                </span>
              </p>
              {h.reason_code && <p className="mt-1 text-app-muted">Reason: {reasonLabel(codes, h.reason_code)}</p>}
              {h.note && <p className="mt-1 whitespace-pre-line text-white">{maskAccountsInText(h.note)}</p>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
