import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { ModerationQueue } from "./moderation-queue";

export const metadata: Metadata = { title: "Review moderation" };

export default function ModerationPage() {
  return (
    <PageShell
      title="Review moderation"
      description="Reported and held reviews. Every decision needs a reason, is audit-logged and updates the place's ratings."
      width="wide"
    >
      <RequireAuth roles={["moderator", "admin"]}>
        <ModerationQueue />
      </RequireAuth>
    </PageShell>
  );
}
