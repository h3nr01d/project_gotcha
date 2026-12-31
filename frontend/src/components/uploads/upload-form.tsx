"use client";

import { useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { Download, Upload as UploadIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { fieldClass } from "@/components/ui/input";
import { ApiError, api, errorMessage } from "@/lib/api";
import type { FieldError, UploadCreated, UploadIssue } from "@/lib/api-types";
import {
  MAX_UPLOAD_MB,
  REQUIRED_COLUMNS,
  fileProblem,
  formatPayPeriod,
  problemText,
  templateHref,
  toPayPeriod,
} from "@/lib/uploads";
import { cn } from "@/lib/utils";

type Phase =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "done"; upload: UploadCreated }
  | { kind: "failed"; message: string; problems: FieldError[] };

const fileInput = cn(
  fieldClass,
  "file:mr-3 file:rounded-md file:border-0 file:bg-white/10 file:px-3 file:py-1 file:text-sm file:text-white",
);

/** Row/column problems only: the backend never sends cell values, and neither do we (FR-002). */
function IssueTable({ caption, issues }: { caption: string; issues: (FieldError | UploadIssue)[] }) {
  return (
    <div className="max-h-80 overflow-auto rounded-lg border border-app-border">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-app-bg text-xs uppercase tracking-wide text-app-muted">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Row</th>
            <th scope="col" className="px-3 py-2 font-medium">Column</th>
            <th scope="col" className="px-3 py-2 font-medium">Problem</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-app-border">
          {issues.map((p, i) => (
            <tr key={i}>
              <td className="px-3 py-2 tabular-nums text-app-muted">{p.row ?? "—"}</td>
              <td className="px-3 py-2 font-mono text-xs text-white">{p.column ?? "—"}</td>
              <td className="px-3 py-2 text-white">{problemText(p)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Accepted({ upload, onAgain }: { upload: UploadCreated; onAgain: () => void }) {
  const qualityEntries = Object.entries(upload.quality).filter(([, n]) => n > 0);
  return (
    <section aria-labelledby="accepted-title" className="space-y-4 rounded-xl border border-app-border bg-white/[0.02] p-5">
      <div role="status">
        <h2 id="accepted-title" className="text-lg font-semibold text-white">
          Upload queued for analysis
        </h2>
        <p className="text-sm text-app-muted">
          {upload.filename} · {formatPayPeriod(upload.pay_period)} · {upload.total_rows.toLocaleString("en-NG")} rows
        </p>
      </div>

      {upload.dropped_columns.length > 0 && (
        <p className="text-sm text-app-muted">
          Ignored columns the analysis does not use:{" "}
          <span className="font-mono text-xs text-white">{upload.dropped_columns.join(", ")}</span>
        </p>
      )}

      {qualityEntries.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-white">Data-quality counts</h3>
          <ul className="mt-1 flex flex-wrap gap-2 text-xs">
            {qualityEntries.map(([code, n]) => (
              <li key={code} className="rounded-md bg-white/5 px-2 py-1 text-app-muted">
                <span className="font-mono">{code}</span>: <span className="text-white tabular-nums">{n.toLocaleString("en-NG")}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {upload.warnings.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-medium text-white">
            Accepted with {upload.warnings.length === 200 ? "at least 200" : upload.warnings.length} warning
            {upload.warnings.length === 1 ? "" : "s"}
          </h3>
          <p className="text-xs text-app-muted">These rows were kept. Fix them in the source system before the next pay run.</p>
          <IssueTable caption="Warnings" issues={upload.warnings} />
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <Button asChild>
          <Link href="/uploads">Track it on Uploads</Link>
        </Button>
        <Button type="button" variant="outline" onClick={onAgain}>
          Upload another file
        </Button>
      </div>
    </section>
  );
}

/** Payroll CSV upload with its pay period (FR-001, FR-002, DEC-026). Sent once; never retried. */
export function UploadForm() {
  const [file, setFile] = useState<File | null>(null);
  const [month, setMonth] = useState("");
  const [touched, setTouched] = useState(false);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [formKey, setFormKey] = useState(0);
  const sending = useRef(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const monthRef = useRef<HTMLInputElement>(null);

  const fileError = file ? fileProblem(file) : "Choose a payroll CSV file.";
  const payPeriod = toPayPeriod(month);
  const monthError = payPeriod ? null : "Choose the pay month this file covers.";

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    // Take the user to the first field that needs fixing.
    if (fileError) fileRef.current?.focus();
    else if (monthError) monthRef.current?.focus();
    if (fileError || monthError || !file || !payPeriod || sending.current) return;
    sending.current = true;
    setPhase({ kind: "sending" });
    try {
      setPhase({ kind: "done", upload: await api.createUpload(file, payPeriod) });
    } catch (err) {
      setPhase({
        kind: "failed",
        message: errorMessage(err),
        problems: err instanceof ApiError ? err.fieldErrors : [],
      });
    } finally {
      sending.current = false;
    }
  }

  function again() {
    setFile(null);
    setMonth("");
    setTouched(false);
    setPhase({ kind: "idle" });
    setFormKey((k) => k + 1);
  }

  if (phase.kind === "done") return <Accepted upload={phase.upload} onAgain={again} />;

  const busy = phase.kind === "sending";
  return (
    <form key={formKey} onSubmit={submit} noValidate className="max-w-2xl space-y-5 rounded-xl border border-app-border bg-white/[0.02] p-4 sm:p-6" aria-busy={busy}>
      <div className="space-y-1.5">
        <label htmlFor="payroll-file" className="text-sm font-medium text-white">
          Payroll CSV
        </label>
        <input
          ref={fileRef}
          id="payroll-file"
          name="file"
          type="file"
          accept=".csv,text/csv"
          disabled={busy}
          aria-invalid={touched && !!fileError}
          aria-describedby="payroll-file-help payroll-file-error"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className={fileInput}
        />
        <p id="payroll-file-error" className="text-xs text-app-danger" aria-live="polite">
          {touched && fileError}
        </p>
        <div id="payroll-file-help" className="space-y-1 text-xs text-app-muted">
          <p>
            Up to {MAX_UPLOAD_MB} MB and 50,000 rows. Required columns:{" "}
            <span className="font-mono text-white/80">{REQUIRED_COLUMNS.join(", ")}</span>, plus{" "}
            <span className="font-mono text-white/80">bank_name</span> or <span className="font-mono text-white/80">bank_code</span>.
          </p>
          <a
            href={templateHref()}
            download="payroll-template.csv"
            className="inline-flex items-center gap-1.5 py-1 text-sm text-app-accent hover:underline pointer-coarse:min-h-11"
          >
            <Download className="size-4" aria-hidden />
            Download the template
          </a>
        </div>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="pay-period" className="text-sm font-medium text-white">
          Pay period
        </label>
        <input
          ref={monthRef}
          id="pay-period"
          name="pay_period"
          type="month"
          required
          value={month}
          disabled={busy}
          aria-invalid={touched && !!monthError}
          aria-describedby="pay-period-help pay-period-error"
          onChange={(e) => setMonth(e.target.value)}
          className={cn(fieldClass, "max-w-xs")}
        />
        <p id="pay-period-error" className="text-xs text-app-danger" aria-live="polite">
          {touched && monthError}
        </p>
        <p id="pay-period-help" className="text-xs text-app-muted">
          The month this payroll pays. Attendance and length of service are measured to its last day.
        </p>
      </div>

      {phase.kind === "failed" && (
        <div role="alert" className="space-y-2 rounded-lg border border-app-danger/40 bg-app-danger/10 p-3">
          <p className="text-sm text-white">{phase.message}</p>
          {phase.problems.length > 0 && (
            <>
              <p className="text-xs text-app-muted">
                {phase.problems.length === 200 ? "The first 200 problems" : "Problems"}, by row and column. Fix them and upload again.
              </p>
              <IssueTable caption="Problems in the file" issues={phase.problems} />
            </>
          )}
        </div>
      )}

      <Button type="submit" disabled={busy}>
        <UploadIcon className="size-4" aria-hidden />
        {busy ? "Uploading…" : "Upload and analyse"}
      </Button>
    </form>
  );
}
