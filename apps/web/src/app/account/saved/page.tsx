import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { SavedPlaces } from "./saved-places";

export const metadata: Metadata = { title: "Saved places" };

export default function SavedPlacesPage() {
  return (
    <PageShell
      title="Saved places"
      description="Places you saved from a place page or with “Save” on a recommendation."
      width="wide"
    >
      <RequireAuth>
        <SavedPlaces />
      </RequireAuth>
    </PageShell>
  );
}
