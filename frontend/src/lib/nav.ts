import { Briefcase, FileStack, Network, Upload, Wallet, type LucideIcon } from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };

/** Sidebar order follows the workflow: upload, review uploads, work cases, inspect links, pay. */
export const NAV_ITEMS: readonly NavItem[] = [
  { href: "/upload", label: "Upload", icon: Upload },
  { href: "/uploads", label: "Uploads", icon: FileStack },
  { href: "/cases", label: "Cases", icon: Briefcase },
  { href: "/network", label: "Network", icon: Network },
  { href: "/payouts", label: "Payouts", icon: Wallet },
];

/** The nav item a path belongs to; `/uploads/123` matches Uploads, never Upload. */
export function activeNavItem(pathname: string): NavItem | undefined {
  return NAV_ITEMS.find(({ href }) => pathname === href || pathname.startsWith(`${href}/`));
}
