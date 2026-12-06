import { SessionWatcher } from "@/components/auth/session-watcher";
import { AppShell } from "@/components/layout/app-shell";

/** Signed-in area. The proxy has already checked the session before this renders. */
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <AppShell>
      <SessionWatcher />
      {children}
    </AppShell>
  );
}
