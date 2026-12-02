import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { AdminPlaces } from "./admin-places";

export const metadata: Metadata = { title: "Manage food places" };

export default function AdminPlacesPage() {
  return (
    <PageShell
      title="Food places"
      description="Drafts and archived places are never shown publicly."
      width="wide"
    >
      <RequireAuth roles={["admin"]}>
        <AdminPlaces />
      </RequireAuth>
    </PageShell>
  );
}
