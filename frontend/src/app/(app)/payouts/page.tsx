import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = { title: "Payouts" };

/** Gotcha moves no money in the MVP: it stops at the approved payee list (DEC-029). */
export default function Page() {
  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader
        title="Payouts"
        description="Gotcha does not send payments. Download the payee list from an upload's Results page, then pay the approved records through your own bank or payroll system."
      />
      <Button asChild>
        <Link href="/uploads">Choose an upload</Link>
      </Button>
    </div>
  );
}
