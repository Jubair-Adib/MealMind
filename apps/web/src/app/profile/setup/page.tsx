import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { ProfileForm } from "./profile-form";

export const metadata: Metadata = { title: "Student profile" };

export default function ProfileSetupPage() {
  return (
    <PageShell
      title="Student profile"
      description="This helps tailor suggestions to where you study and live. It does not verify that you are a DU student."
    >
      <RequireAuth>
        <ProfileForm />
      </RequireAuth>
    </PageShell>
  );
}
