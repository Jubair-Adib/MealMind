import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { PlacesExplorer } from "./places-explorer";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = { title: "Find food near campus" };

export default function PlacesPage() {
  return (
    <div className="mx-auto w-full max-w-(--container) flex-1 px-4 pt-8 pb-16 sm:pt-12">
      <PageHeader
        title={"Find food near campus"}
        description={
          <>
            Canteens, hall dining, restaurants, cafés, tong shops and street food around the
            University of Dhaka. Prices are in taka and show when they were last checked.
          </>
        }
      />
      <div className="mt-8">
        <Suspense fallback={<Skeleton className="h-40 w-full" />}>
          <PlacesExplorer />
        </Suspense>
      </div>
    </div>
  );
}
