import type { HealthResponse } from "@/types/api";
import { apiFetch } from "@/services/api-client";

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health", {
    signal,
    // The API answers 503 with a "degraded" health body when a dependency is down.
    acceptStatuses: [503],
  });
}
