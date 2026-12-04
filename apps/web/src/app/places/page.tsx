import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { PlacesExplorer } from "./places-explorer";

export const metadata: Metadata = { title: "Find food near campus" };

export default function PlacesPage() {
  return (
    <div className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:py-10">
      <h1 className="text-3xl font-bold sm:text-4xl">Find food near campus</h1>
      <p className="mt-1 max-w-2xl text-muted-foreground">
        Canteens, hall dining, restaurants, cafés, tong shops and street food around the University
        of Dhaka. Prices are in taka and show when they were last checked.
      </p>
      <div className="mt-6">
        <Suspense fallback={<Skeleton className="h-40 w-full" />}>
          <PlacesExplorer />
        </Suspense>
      </div>
    </div>
  );
}
