import type { Metadata } from "next";

import { PagePlaceholder } from "@/components/layout/page-placeholder";

export const metadata: Metadata = { title: "Upload" };

export default function Page() {
  return <PagePlaceholder title="Upload" description="Upload a payroll CSV to score it against the detection rules." issue="PRO-36" />;
}
