import type { Metadata } from "next";

import { PagePlaceholder } from "@/components/layout/page-placeholder";

export const metadata: Metadata = { title: "Cases" };

export default function Page() {
  return <PagePlaceholder title="Cases" description="Flagged records waiting for review, with the rules that fired." issue="PRO-37" />;
}
