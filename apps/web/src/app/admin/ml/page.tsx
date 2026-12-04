import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { MLDashboard } from "./ml-dashboard";

export const metadata: Metadata = { title: "Learned ranking" };

export default function MLDashboardPage() {
  return (
    <div className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:py-12">
      <h1 className="text-2xl font-semibold tracking-tight">
        Learned ranking — research dashboard
      </h1>
      <p className="mt-2 text-sm text-muted-foreground">
        Model versions, evaluation against the Phase 6 weighted engine, feature importance and
        activation history for your institution.
      </p>
      <div className="mt-6">
        <RequireAuth roles={["admin"]}>
          <MLDashboard />
        </RequireAuth>
      </div>
    </div>
  );
}
