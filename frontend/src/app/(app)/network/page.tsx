import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { UploadPicker } from "@/components/uploads/upload-picker";

export const metadata: Metadata = { title: "Network" };

/** The network is per upload: pick one (FR-025). */
export default function Page() {
  return (
    <div className="space-y-5">
      <PageHeader title="Network" description="Choose an upload to see records that share a bank account or biometric ID." />
      <UploadPicker base="/network" />
    </div>
  );
}
