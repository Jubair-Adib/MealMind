import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { ImportManager } from "./import-manager";

export const metadata: Metadata = { title: "Dataset imports" };

export default function ImportsPage() {
  return (
    <PageShell
      title="Dataset imports"
      description="Import data collected by the MealMind team. Every committed file is kept verbatim and can be downloaded again."
      width="wide"
    >
      <RequireAuth roles={["admin"]}>
        <ImportManager />
      </RequireAuth>
    </PageShell>
  );
}
