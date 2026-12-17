import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/data/states";
import { ResultsView } from "@/components/results/results-view";

export const metadata: Metadata = { title: "Results" };

export default function ResultsPage({ params }: PageProps<"/results/[uploadId]">) {
  return (
    <Suspense fallback={<LoadingState label="Loading results…" />}>
      <ResultsView params={params} />
    </Suspense>
  );
}
