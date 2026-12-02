import type { Metadata } from "next";
import { Suspense } from "react";
import { PageShell } from "@/components/layout/page-shell";
import { Skeleton } from "@/components/ui/skeleton";
import { PlacesExplorer } from "./places-explorer";

export const metadata: Metadata = { title: "Find food near campus" };

export default function PlacesPage() {
  return (
    <PageShell
      title="Find food near campus"
      description="Canteens, hall dining, restaurants, cafés, tong shops and street food around the University of Dhaka. Prices are in taka and show when they were last checked."
      width="wide"
    >
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <PlacesExplorer />
      </Suspense>
    </PageShell>
  );
}
