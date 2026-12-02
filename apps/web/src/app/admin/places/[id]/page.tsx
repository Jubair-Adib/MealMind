import type { Metadata } from "next";
import { Suspense } from "react";
import { RequireAuth } from "@/components/auth/require-auth";
import { Skeleton } from "@/components/ui/skeleton";
import { EditPlace } from "./edit-place";

export const metadata: Metadata = { title: "Edit food place" };

export default function EditPlacePage() {
  return (
    <div className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:py-12">
      <Suspense fallback={<Skeleton className="h-64 w-full" />}>
        <RequireAuth roles={["admin"]}>
          <EditPlace />
        </RequireAuth>
      </Suspense>
    </div>
  );
}
