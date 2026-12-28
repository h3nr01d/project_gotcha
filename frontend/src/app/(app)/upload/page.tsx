import type { Metadata } from "next";

import { UploadForm } from "@/components/uploads/upload-form";

export const metadata: Metadata = { title: "Upload" };

export default function UploadPage() {
  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-white">Upload payroll</h1>
        <p className="text-sm text-app-muted">
          Score a payroll CSV against the detection rules. Analysis runs in the background; track it on Uploads.
        </p>
      </header>
      <UploadForm />
    </div>
  );
}
