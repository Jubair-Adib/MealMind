import { roundCoordinate, type Origin } from "@/lib/location";
import { apiFetch } from "@/services/api-client";
import type { AssistantQuery, AssistantResponse } from "@/types/api";

/** POST keeps the question out of URLs and access logs; the server never stores it. */
export function askAssistant(query: string, origin: Origin | null, signal?: AbortSignal) {
  const body: AssistantQuery = { query };
  if (origin?.kind === "area" && origin.areaSlug) body.near_area = origin.areaSlug;
  else if (origin) {
    body.near_lat = roundCoordinate(origin.latitude);
    body.near_lon = roundCoordinate(origin.longitude);
  }
  return apiFetch<AssistantResponse>("/assistant/search", { method: "POST", json: body, signal });
}
