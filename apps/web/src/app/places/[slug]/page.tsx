import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { PlaceDetailView } from "./place-detail";

export const metadata: Metadata = { title: "Food place" };

export default function PlacePage() {
  return (
    <div className="flex w-full flex-1 flex-col">
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <PlaceDetailView />
      </Suspense>
    </div>
  );
}
