import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/data/states";
import { NetworkView } from "@/components/network/network-view";

export const metadata: Metadata = { title: "Network" };

export default function NetworkPage({ params }: PageProps<"/network/[uploadId]">) {
  return (
    <Suspense fallback={<LoadingState label="Loading network…" />}>
      <NetworkView params={params} />
    </Suspense>
  );
}
