import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { HealthyFood } from "./healthy-food";

export const metadata: Metadata = { title: "Healthy food near campus" };

export default function HealthyPage() {
  return (
    <PageShell
      title="Healthy food near campus"
      description="Filter menu items by protein, calories, oil, balance and value. Every number is per serving and says whether it is an estimate or verified."
      width="wide"
    >
      <HealthyFood />
    </PageShell>
  );
}
