import { cn } from "@/lib/utils";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export function Input({ className, type, ...props }: InputProps) {
  return (
    <input
      type={type}
      className={cn(
        "flex w-full rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm text-white",
        "placeholder:text-app-muted outline-none transition-colors",
        "focus-visible:border-app-accent focus-visible:ring-2 focus-visible:ring-app-accent/60",
        "disabled:cursor-not-allowed disabled:opacity-50",
        className
      )}
      {...props}
    />
  );
}
