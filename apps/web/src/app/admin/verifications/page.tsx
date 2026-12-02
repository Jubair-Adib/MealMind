import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { ReviewQueue } from "./review-queue";

export const metadata: Metadata = { title: "DU verification review" };

export default function AdminVerificationsPage() {
  return (
    <PageShell
      title="DU-student verification review"
      description="Approve only after checking the student's evidence yourself. Every decision is audit-logged."
      width="wide"
    >
      <RequireAuth roles={["moderator", "admin"]}>
        <ReviewQueue />
      </RequireAuth>
    </PageShell>
  );
}
