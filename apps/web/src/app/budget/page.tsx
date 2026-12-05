import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { BudgetPlanner } from "./budget-planner";

export const metadata: Metadata = { title: "Meal budget planner" };

export default function BudgetPage() {
  return (
    <PageShell
      title="Meal budget planner"
      description="Set a daily or multi-day food budget, split it over your meals, and see what each meal's amount buys near campus."
      width="wide"
    >
      <BudgetPlanner />
    </PageShell>
  );
}
