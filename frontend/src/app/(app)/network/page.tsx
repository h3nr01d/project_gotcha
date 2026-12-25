import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Network" };

/** The network is per upload: pick one from the uploads list (FR-025). */
export default function Page() {
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-semibold tracking-tight text-white">Network</h1>
      <p className="text-sm text-app-muted">
        Records paid into the same bank account or sharing a biometric ID. Open a completed upload&apos;s network from the{" "}
        <Link href="/uploads" className="text-app-accent hover:underline">
          uploads list
        </Link>
        .
      </p>
    </div>
  );
}
