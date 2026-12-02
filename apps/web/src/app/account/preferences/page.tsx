import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { PreferencesForm } from "./preferences-form";

export const metadata: Metadata = { title: "Recommendation preferences" };

export default function PreferencesPage() {
  return (
    <PageShell
      title="Recommendation preferences"
      description="Tell MealMind what matters to you. Weights are normalized so they always add up to 100%."
      width="wide"
    >
      <RequireAuth>
        <PreferencesForm />
      </RequireAuth>
    </PageShell>
  );
}
