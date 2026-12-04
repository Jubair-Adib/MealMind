import { apiFetch } from "@/services/api-client";
import type { ModelDetail, ModelList } from "@/types/api";

/** Admin-only learned-ranker management (research dashboard). */
export const listModels = (signal?: AbortSignal) =>
  apiFetch<ModelList>("/admin/ml/models", { signal });

export const getModel = (version: string, signal?: AbortSignal) =>
  apiFetch<ModelDetail>(`/admin/ml/models/${encodeURIComponent(version)}`, { signal });

export const setActiveModel = (modelVersion: string | null, reason: string) =>
  apiFetch<ModelList>("/admin/ml/activation", {
    method: "POST",
    json: { model_version: modelVersion, reason },
  });

export const rollbackModel = (reason: string) =>
  apiFetch<ModelList>("/admin/ml/rollback", { method: "POST", json: { reason } });
