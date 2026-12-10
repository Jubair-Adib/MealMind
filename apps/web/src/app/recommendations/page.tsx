import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { RecommendationsView } from "./recommendations-view";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = {
  title: "For you",
  description: "Explained food-place recommendations for your budget, location and priorities.",
};

export default function RecommendationsPage() {
  return (
    <div className="mx-auto w-full max-w-(--container) flex-1 px-4 pt-8 pb-16 sm:pt-12">
      <PageHeader
        title={"Recommended for you"}
        description={
          <>
            Ranked by your budget, distance and what matters to you — with the reasons behind every
            place.{" "}
            <Link href="/campus" className="font-medium text-teal underline">
              See what your department and hall like
            </Link>
          </>
        }
      />
      <div className="mt-8">
        <Suspense fallback={<Skeleton className="h-64 w-full rounded-xl" />}>
          <RecommendationsView />
        </Suspense>
      </div>
    </div>
  );
}
