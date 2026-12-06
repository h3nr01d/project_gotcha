import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold transition-colors",
  {
    variants: {
      variant: {
        default: "bg-app-accent/10 text-app-accent ring-1 ring-app-accent/25",
        danger: "bg-app-danger/10 text-app-danger ring-1 ring-app-danger/25",
        success: "bg-app-success/10 text-app-success ring-1 ring-app-success/25",
        warning: "bg-orange-500/10 text-orange-400 ring-1 ring-orange-500/25",
        muted: "bg-white/5 text-app-muted ring-1 ring-white/10",
      },
    },
    defaultVariants: { variant: "default" },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
