import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { MLDashboard } from "./ml-dashboard";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = { title: "Learned ranking" };

export default function MLDashboardPage() {
  return (
    <div className="w-full max-w-6xl min-w-0 px-4 pt-8 pb-16 sm:px-8">
      <PageHeader
        title="Learned ranking"
        description={
          <>
            Model versions, evaluation against the Phase 6 weighted engine, feature importance and
            activation history for your institution.
          </>
        }
      />
      <div className="mt-8">
        <RequireAuth roles={["admin"]}>
          <MLDashboard />
        </RequireAuth>
      </div>
    </div>
  );
}
