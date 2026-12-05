import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { MealPlanner } from "./meal-planner";

export const metadata: Metadata = { title: "Plan your next meal" };

export default function PlanPage() {
  return (
    <PageShell
      title="Plan your next meal"
      description="Tell a canteen what you will probably eat. There is no payment and no order: it only helps the canteen cook the right amount."
      width="wide"
    >
      <RequireAuth>
        <MealPlanner />
      </RequireAuth>
    </PageShell>
  );
}
