import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { VerificationView } from "./verification-view";

export const metadata: Metadata = { title: "Verification status" };

export default function VerificationPage() {
  return (
    <PageShell title="Verification status" width="wide">
      <RequireAuth>
        <VerificationView />
      </RequireAuth>
    </PageShell>
  );
}
