import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { UploadPicker } from "@/components/uploads/upload-picker";

export const metadata: Metadata = { title: "Cases" };

/** Cases are per upload: pick one (FR-022). */
export default function Page() {
  return (
    <div className="space-y-5">
      <PageHeader title="Cases" description="Choose an upload to review its flagged records." />
      <UploadPicker base="/cases" />
    </div>
  );
}
