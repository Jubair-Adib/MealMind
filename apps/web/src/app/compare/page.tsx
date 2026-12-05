import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { PageShell } from "@/components/layout/page-shell";
import { PlaceComparison } from "./place-comparison";

export const metadata: Metadata = { title: "Compare places side by side" };

export default function ComparePage() {
  return (
    <PageShell
      title="Compare places side by side"
      description="Pick two or three places and see price, walking time, taste, hygiene, environment, reviews and your match score in one table, with the same budget and starting point."
      width="wide"
    >
      <Suspense fallback={<Skeleton className="h-96 w-full rounded-lg" />}>
        <PlaceComparison />
      </Suspense>
    </PageShell>
  );
}
