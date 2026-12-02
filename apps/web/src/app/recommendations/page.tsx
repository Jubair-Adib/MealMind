import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { RecommendationsView } from "./recommendations-view";

export const metadata: Metadata = {
  title: "For you",
  description: "Explained food-place recommendations for your budget, location and priorities.",
};

export default function RecommendationsPage() {
  return (
    <div className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:py-12">
      <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Recommended for you</h1>
      <p className="mt-2 text-muted-foreground">
        Ranked by your budget, distance and what matters to you — with the reasons behind every
        place.
      </p>
      <div className="mt-6">
        <Suspense fallback={<Skeleton className="h-64 w-full rounded-xl" />}>
          <RecommendationsView />
        </Suspense>
      </div>
    </div>
  );
}
