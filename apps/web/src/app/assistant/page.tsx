import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { FoodAssistant } from "./food-assistant";

export const metadata: Metadata = { title: "Ask MealMind" };

export default function AssistantPage() {
  return (
    <PageShell
      title="Ask MealMind"
      description="Ask in Bangla, English or Banglish. MealMind reads your budget, place, dish and preferences from the question and answers only from its own listings and recorded prices."
      width="wide"
    >
      <FoodAssistant />
    </PageShell>
  );
}
