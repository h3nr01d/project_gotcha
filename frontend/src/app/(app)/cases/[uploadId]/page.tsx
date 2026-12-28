import type { Metadata } from "next";
import { Suspense } from "react";

import { CasesView } from "@/components/cases/cases-view";
import { LoadingState } from "@/components/data/states";

export const metadata: Metadata = { title: "Cases" };

export default function CasesPage({ params }: PageProps<"/cases/[uploadId]">) {
  return (
    <Suspense fallback={<LoadingState label="Loading cases…" />}>
      <CasesView params={params} />
    </Suspense>
  );
}
