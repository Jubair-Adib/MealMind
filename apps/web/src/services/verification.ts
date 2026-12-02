import { apiFetch } from "@/services/api-client";
import type {
  EvidenceType,
  MyVerificationStatus,
  Page,
  ReviewQueueItem,
  VerificationRequest,
  VerificationRequestStatus,
} from "@/types/api";

export const getMyVerification = () => apiFetch<MyVerificationStatus>("/verification/du");

export const submitVerification = (evidenceType: EvidenceType, evidenceDescription: string) =>
  apiFetch<MyVerificationStatus>("/verification/du", {
    method: "POST",
    json: { evidence_type: evidenceType, evidence_description: evidenceDescription },
  });

export const withdrawVerification = (id: string) =>
  apiFetch<MyVerificationStatus>(`/verification/du/${encodeURIComponent(id)}/withdraw`, {
    method: "POST",
  });

export const listReviewQueue = (status: VerificationRequestStatus = "pending", offset = 0) =>
  apiFetch<Page<ReviewQueueItem>>(
    `/admin/verification-requests?status=${status}&limit=20&offset=${offset}`,
  );

export const decideVerification = (id: string, approve: boolean, decisionNote: string) =>
  apiFetch<VerificationRequest>(
    `/admin/verification-requests/${encodeURIComponent(id)}/${approve ? "approve" : "reject"}`,
    { method: "POST", json: { decision_note: decisionNote } },
  );
