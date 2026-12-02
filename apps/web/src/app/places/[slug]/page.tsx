import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { PlaceDetailView } from "./place-detail";

export const metadata: Metadata = { title: "Food place" };

export default function PlacePage() {
  return (
    <div className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:py-12">
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <PlaceDetailView />
      </Suspense>
    </div>
  );
}
