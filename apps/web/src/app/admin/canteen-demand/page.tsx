import type { Metadata } from "next";
import { Suspense } from "react";
import { RequireAuth } from "@/components/auth/require-auth";
import { Skeleton } from "@/components/ui/skeleton";
import { CanteenDemand } from "./canteen-demand";

export const metadata: Metadata = { title: "Canteen dashboard" };

export default function CanteenDemandPage() {
  return (
    <div className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:py-12">
      <h1 className="text-2xl font-semibold tracking-tight">Canteen dashboard and demand</h1>
      <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
        A day&rsquo;s sales, revenue, leftovers and rating, and how much of each item to prepare,
        learned from the canteen&rsquo;s own sales, prices, pre-orders, leftovers and the academic
        calendar. Record each day&rsquo;s numbers to keep both current.
      </p>
      <div className="mt-6">
        <RequireAuth roles={["admin", "canteen_manager"]}>
          <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
            <CanteenDemand />
          </Suspense>
        </RequireAuth>
      </div>
    </div>
  );
}
