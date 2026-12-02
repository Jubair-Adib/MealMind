import { apiFetch } from "@/services/api-client";
import type { ImportBatch, ImportKind, ImportReport, Page } from "@/types/api";

export const previewImport = (kind: ImportKind, filename: string, content: string) =>
  apiFetch<ImportReport>("/admin/imports/preview", {
    method: "POST",
    json: { kind, filename, content },
  });

export const commitImport = (kind: ImportKind, filename: string, content: string) =>
  apiFetch<ImportReport>("/admin/imports/commit", {
    method: "POST",
    json: { kind, filename, content },
  });

export const listImportBatches = () => apiFetch<Page<ImportBatch>>("/admin/imports?limit=10");

export const templateUrl = (kind: ImportKind) => `/api/v1/admin/imports/templates/${kind}`;
export const rawBatchUrl = (batchId: string) =>
  `/api/v1/admin/imports/${encodeURIComponent(batchId)}/raw`;
