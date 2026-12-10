import type { Metadata } from "next";
import { Suspense } from "react";
import { RequireAuth } from "@/components/auth/require-auth";
import { Skeleton } from "@/components/ui/skeleton";
import { CanteenDemand } from "./canteen-demand";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = { title: "Canteen dashboard" };

export default function CanteenDemandPage() {
  return (
    <div className="w-full max-w-6xl min-w-0 px-4 pt-8 pb-16 sm:px-8">
      <PageHeader
        title={"Canteen dashboard and demand"}
        description={
          <>
            A day&rsquo;s sales, revenue, leftovers and rating, and how much of each item to
            prepare, learned from the canteen&rsquo;s own sales, prices, pre-orders, leftovers and
            the academic calendar. Record each day&rsquo;s numbers to keep both current.
          </>
        }
      />
      <div className="mt-8">
        <RequireAuth roles={["admin", "canteen_manager"]}>
          <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
            <CanteenDemand />
          </Suspense>
        </RequireAuth>
      </div>
    </div>
  );
}
