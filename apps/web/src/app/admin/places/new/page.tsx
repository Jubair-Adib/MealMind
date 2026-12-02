import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { NewPlace } from "./new-place";

export const metadata: Metadata = { title: "New food place" };

export default function NewPlacePage() {
  return (
    <PageShell
      title="New food place"
      description="New places start as drafts. Only enter information you have collected or received with permission."
      width="wide"
    >
      <RequireAuth roles={["admin"]}>
        <NewPlace />
      </RequireAuth>
    </PageShell>
  );
}
