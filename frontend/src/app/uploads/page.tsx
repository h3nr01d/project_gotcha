import type { Metadata } from "next";

import { PagePlaceholder } from "@/components/layout/page-placeholder";

export const metadata: Metadata = { title: "Uploads" };

export default function Page() {
  return <PagePlaceholder title="Uploads" description="Past uploads with their row counts, flags and processing status." issue="PRO-36" />;
}
