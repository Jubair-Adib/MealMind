import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { ComboBuilder } from "./combo-builder";

export const metadata: Metadata = { title: "Build a meal within your budget" };

export default function ComboPage() {
  return (
    <PageShell
      title="Build a meal within your budget"
      description="Set your budget and pick what you want on the plate. MealMind finds the cheapest combination at each place that covers it, and shows what you keep."
      width="wide"
    >
      <ComboBuilder />
    </PageShell>
  );
}
