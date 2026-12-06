import type { Metadata } from "next";

import { PagePlaceholder } from "@/components/layout/page-placeholder";

export const metadata: Metadata = { title: "Network" };

export default function Page() {
  return <PagePlaceholder title="Network" description="Shared accounts, phones and addresses linking employee records." issue="PRO-41" />;
}
