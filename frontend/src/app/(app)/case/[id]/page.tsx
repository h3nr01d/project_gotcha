import type { Metadata } from "next";
import { Suspense } from "react";

import { CaseView } from "@/components/cases/case-view";
import { LoadingState } from "@/components/data/states";

export const metadata: Metadata = { title: "Case" };

export default function CasePage({ params }: PageProps<"/case/[id]">) {
  return (
    <Suspense fallback={<LoadingState label="Loading case…" />}>
      <CaseView params={params} />
    </Suspense>
  );
}
