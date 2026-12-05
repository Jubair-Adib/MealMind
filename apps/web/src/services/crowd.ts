import { apiFetch } from "@/services/api-client";
import type { CrowdLevel, CrowdList, PlaceCrowd, WaitBand } from "@/types/api";

export const getCrowd = (signal?: AbortSignal) => apiFetch<CrowdList>("/crowd", { signal });

export const getPlaceCrowd = (slug: string, signal?: AbortSignal) =>
  apiFetch<PlaceCrowd>(`/places/${encodeURIComponent(slug)}/crowd`, { signal });

export const reportCrowd = (slug: string, level: CrowdLevel, wait_band: WaitBand) =>
  apiFetch<PlaceCrowd>(`/places/${encodeURIComponent(slug)}/crowd-reports`, {
    method: "POST",
    json: { level, wait_band },
  });
