import type { Me, ReasonCode, ReasonCodes, ReviewStatus } from "@/lib/api-types";

/** Same limit as the backend (`review.NOTE_MAX`). */
export const NOTE_MAX = 2000;

/** Button text for moving a case to each status (FR-024, DEC-027). */
export const REVIEW_ACTIONS: Record<ReviewStatus, { label: string; hint: string }> = {
  CLEARED: { label: "Clear", hint: "The record is genuine. It becomes Approved on the payee list." },
  CONFIRMED_GHOST: { label: "Confirm ghost", hint: "The record is not a real employee. It stays Blocked." },
  ESCALATED: { label: "Escalate to approver", hint: "An approver decides. It stays Blocked until then." },
  OPEN: { label: "Reopen", hint: "Undo the decision so the case can be reviewed again." },
};

/** Order the buttons the same way every time, whatever order the server sends. */
const ORDER: ReviewStatus[] = ["CLEARED", "CONFIRMED_GHOST", "ESCALATED", "OPEN"];

/** What this user may change a case at `current` to; empty while `me` is unknown. */
export function allowedActions(me: Me | undefined, current: ReviewStatus): ReviewStatus[] {
  const allowed = new Set(me?.review_actions[current] ?? []);
  return ORDER.filter((s) => allowed.has(s) && s !== current);
}

/** Why there are no buttons, in one sentence. */
export function noActionsReason(me: Me, current: ReviewStatus): string {
  const reviewer = me.roles.some((r) => r === "auditor" || r === "approver");
  if (!reviewer) return "Your role can view cases but not review them. Ask an admin for the auditor or approver role.";
  if (current === "ESCALATED") return "This case is waiting for an approver.";
  return "Only an approver can reopen a decided case.";
}

/** A browser check before sending; the backend checks again. Null when the note is fine. */
export function noteProblem(note: string): string | null {
  const text = note.trim();
  if (!text) return "Write a note explaining the decision.";
  if (text.length > NOTE_MAX) return `Keep the note under ${NOTE_MAX.toLocaleString("en-GB")} characters.`;
  return null;
}

/** The reasons a reviewer can give for moving a case to `target`; empty when it takes none (a reopen). */
export function reasonsFor(codes: ReasonCodes["statuses"] | undefined, target: ReviewStatus): ReasonCode[] {
  return codes?.[target] ?? [];
}

/** Null when the chosen reason fits; otherwise what to tell the reviewer. The backend checks again. */
export function reasonProblem(reasons: ReasonCode[], chosen: string): string | null {
  if (reasons.length === 0) return null;
  if (!chosen) return "Choose a reason for the decision.";
  if (!reasons.some((r) => r.code === chosen)) return "Choose one of the listed reasons.";
  return null;
}

/** The label for a stored code. An unknown code (for example one retired later) shows as itself. */
export function reasonLabel(codes: ReasonCodes["statuses"] | undefined, code: string | null): string | null {
  if (!code) return null;
  for (const list of Object.values(codes ?? {})) {
    const hit = list?.find((r) => r.code === code);
    if (hit) return hit.label;
  }
  return code;
}

/** There are no names in the app yet: show "You" or a short id (no personal data). */
export function reviewerLabel(id: string | null, meId?: string): string {
  if (!id) return "Unknown reviewer";
  if (meId && id === meId) return "You";
  return `User ${id.replace(/-/g, "").slice(0, 8)}`;
}

/** "20 Dec 2026" for a `YYYY-MM-DD` date, the same in every timezone. Returns the raw value if it is not one. */
export function formatDate(value: string): string {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T00:00:00Z`) : null;
  if (!d || Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-GB", { dateStyle: "medium", timeZone: "UTC" });
}

/** "20 Dec 2026, 14:05". Returns the raw value if it is not a date. */
export function formatWhen(iso: string | null, timeZone?: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone });
}
