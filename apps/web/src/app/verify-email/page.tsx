import type { Metadata } from "next";
import { Suspense } from "react";
import { PageShell } from "@/components/layout/page-shell";
import { VerifyEmailForm } from "./verify-email-form";

export const metadata: Metadata = { title: "Confirm email", referrer: "no-referrer" };

export default function VerifyEmailPage() {
  return (
    <PageShell
      title="Confirm your email"
      description="This confirms that you own the email address. If it is a University of Dhaka address (du.ac.bd), your account is also verified as a DU email."
    >
      <Suspense fallback={<p className="text-sm text-muted-foreground">Loading…</p>}>
        <VerifyEmailForm />
      </Suspense>
    </PageShell>
  );
}
