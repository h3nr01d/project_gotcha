import { Briefcase, FileStack, Network, Upload, Wallet, type LucideIcon } from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; also?: readonly string[] };

/** Sidebar order follows the workflow: upload, review uploads, work cases, inspect links, pay. */
export const NAV_ITEMS: readonly NavItem[] = [
  { href: "/upload", label: "Upload", icon: Upload },
  { href: "/uploads", label: "Uploads", icon: FileStack },
  { href: "/cases", label: "Cases", icon: Briefcase, also: ["/case", "/results"] },
  { href: "/network", label: "Network", icon: Network },
  { href: "/payouts", label: "Payouts", icon: Wallet },
];

/** What the header calls the page: Results and Case sit under Cases in the sidebar but have their own names. */
export function pageLabel(pathname: string): string {
  if (pathname.startsWith("/results/")) return "Results";
  if (pathname.startsWith("/case/")) return "Case";
  return activeNavItem(pathname)?.label ?? "Gotcha";
}

/** The nav item a path belongs to; `/uploads/123` matches Uploads, never Upload. */
export function activeNavItem(pathname: string): NavItem | undefined {
  const under = (base: string) => pathname === base || pathname.startsWith(`${base}/`);
  return NAV_ITEMS.find(({ href, also = [] }) => under(href) || also.some(under));
}
