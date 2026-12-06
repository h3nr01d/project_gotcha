import type { Metadata } from "next";

import { PagePlaceholder } from "@/components/layout/page-placeholder";

export const metadata: Metadata = { title: "Payouts" };

export default function Page() {
  return <PagePlaceholder title="Payouts" description="Payout batches for verified or cleared staff, under maker-checker control." issue="PRO-44" />;
}
