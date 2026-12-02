"use client";

import { CircleAlert, CircleCheck, LoaderCircle, TriangleAlert } from "lucide-react";
import { useApiHealth } from "@/hooks/use-api-health";

/** Developer-facing connectivity indicator (Phase 1 foundation only). */
export function ApiStatus() {
  const state = useApiHealth();

  if (state.kind === "loading") {
    return (
      <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
        <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
        Checking API connection…
      </p>
    );
  }

  if (state.kind === "error") {
    return (
      <p role="status" className="flex items-center gap-2 text-sm text-destructive">
        <CircleAlert className="size-4" aria-hidden="true" />
        API unreachable: {state.message}
      </p>
    );
  }

  const { data } = state;
  const healthy = data.status === "ok";
  const Icon = healthy ? CircleCheck : TriangleAlert;
  return (
    <div role="status" className="space-y-1 text-sm">
      <p
        className={`flex items-center gap-2 font-medium ${healthy ? "text-emerald-700 dark:text-emerald-400" : "text-amber-700 dark:text-amber-400"}`}
      >
        <Icon className="size-4" aria-hidden="true" />
        API {data.status} · v{data.version} ({data.environment})
      </p>
      <p className="text-muted-foreground">
        Database: {data.checks.database} · PostGIS: {data.checks.postgis}
      </p>
    </div>
  );
}
