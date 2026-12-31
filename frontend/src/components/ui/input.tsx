import { cn } from "@/lib/utils";

/** One look for every input, select and textarea. */
export const fieldClass = cn(
  "block w-full rounded-lg border border-app-border bg-white/[0.03] px-3 py-2 text-sm text-white pointer-coarse:min-h-11",
  "placeholder:text-app-muted outline-none transition-colors",
  "focus-visible:border-app-accent focus-visible:ring-2 focus-visible:ring-app-accent/60",
  "aria-invalid:border-app-danger",
  "disabled:cursor-not-allowed disabled:opacity-50",
);

/** Selects need an opaque background, or some browsers draw their option list on white. */
export const selectClass = cn(fieldClass, "h-9 bg-app-bg px-2 py-0");

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export function Input({ className, type, ...props }: InputProps) {
  return (
    <input
      type={type}
      className={cn(fieldClass, className)}
      {...props}
    />
  );
}
