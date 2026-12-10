import { apiFetch } from "@/services/api-client";
import { publicConfig } from "@/lib/config";
import type {
  EvidenceType,
  MyVerificationStatus,
  Page,
  ReviewQueueItem,
  VerificationRequest,
  VerificationRequestStatus,
} from "@/types/api";

export const getMyVerification = () => apiFetch<MyVerificationStatus>("/verification/du");

export const submitVerification = (
  evidenceType: EvidenceType,
  evidenceDescription: string,
  proof?: { dataBase64: string; filename: string } | null,
) =>
  apiFetch<MyVerificationStatus>("/verification/du", {
    method: "POST",
    json: {
      evidence_type: evidenceType,
      evidence_description: evidenceDescription,
      ...(proof ? { proof_data_base64: proof.dataBase64, proof_filename: proof.filename } : {}),
    },
  });

export const verificationProofUrl = (id: string) =>
  `${publicConfig.apiBasePath}/verification/du/${encodeURIComponent(id)}/proof`;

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
