import type { Metadata } from "next";
import Link from "next/link";
import { SurveyResults } from "./survey-results";

export const metadata: Metadata = {
  title: "Student survey",
  description:
    "What University of Dhaka students told MealMind about budgets, walking, hygiene and food quality, and how those answers shape recommendations.",
};

export default function SurveyPage() {
  return (
    <div className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight">What DU students told us</h1>
      <p className="mt-2 max-w-2xl text-muted-foreground">
        Results of the MealMind food-preference survey of University of Dhaka students. Only totals
        are shown: no names or individual answers. Departments, halls and other details about
        students appear only for groups of at least five, and rare answers are combined.
      </p>
      <div className="mt-8">
        <SurveyResults />
      </div>
      <p className="mt-10 text-sm">
        <Link
          href="/about/data"
          className="font-medium text-teal underline-offset-4 hover:underline"
        >
          How data and ratings work
        </Link>
      </p>
    </div>
  );
}
