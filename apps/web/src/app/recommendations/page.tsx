import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { RecommendationsView } from "./recommendations-view";

export const metadata: Metadata = {
  title: "For you",
  description: "Explained food-place recommendations for your budget, location and priorities.",
};

export default function RecommendationsPage() {
  return (
    <div className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:py-10">
      <h1 className="text-3xl font-bold sm:text-4xl">Recommended for you</h1>
      <p className="mt-1 max-w-2xl text-muted-foreground">
        Ranked by your budget, distance and what matters to you — with the reasons behind every
        place.{" "}
        <Link href="/campus" className="font-medium text-teal underline">
          See what your department and hall like
        </Link>
      </p>
      <div className="mt-6">
        <Suspense fallback={<Skeleton className="h-64 w-full rounded-xl" />}>
          <RecommendationsView />
        </Suspense>
      </div>
    </div>
  );
}
