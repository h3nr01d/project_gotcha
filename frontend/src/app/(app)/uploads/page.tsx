import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/data/states";
import { UploadsView } from "@/components/uploads/uploads-view";

export const metadata: Metadata = { title: "Uploads" };

export default function UploadsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading uploads…" rows={5} />}>
      <UploadsView />
    </Suspense>
  );
}
