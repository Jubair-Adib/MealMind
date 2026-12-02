import { apiFetch } from "@/services/api-client";
import type {
  AccountReview,
  Deployment,
  ModerationQueueItem,
  Page,
  ReportReason,
  Review,
  ReviewInput,
  ReviewListResponse,
  ReviewReport,
  ReviewSort,
} from "@/types/api";

const slugPath = (slug: string) => `/places/${encodeURIComponent(slug)}`;

export const getDeployment = () => apiFetch<Deployment>("/deployment");

export const listReviews = (
  slug: string,
  {
    sort = "newest",
    offset = 0,
    limit = 10,
  }: { sort?: ReviewSort; offset?: number; limit?: number },
  signal?: AbortSignal,
) =>
  apiFetch<ReviewListResponse>(
    `${slugPath(slug)}/reviews?sort=${sort}&limit=${limit}&offset=${offset}`,
    { signal },
  );

export const getMyReview = (slug: string) => apiFetch<Review>(`${slugPath(slug)}/reviews/me`);

export const saveReview = (slug: string, input: ReviewInput) =>
  apiFetch<Review>(`${slugPath(slug)}/reviews/me`, { method: "PUT", json: input });

export const withdrawReview = (slug: string) =>
  apiFetch<Review>(`${slugPath(slug)}/reviews/me`, { method: "DELETE" });

export const listMyReviews = (offset = 0) =>
  apiFetch<Page<AccountReview>>(`/me/reviews?limit=20&offset=${offset}`);

export const reportReview = (id: string, reason: ReportReason, details: string | null) =>
  apiFetch<ReviewReport>(`/reviews/${encodeURIComponent(id)}/reports`, {
    method: "POST",
    json: { reason, details },
  });

export const listModerationQueue = (state: "open" | "hidden", offset = 0) =>
  apiFetch<Page<ModerationQueueItem>>(
    `/moderation/reviews?state=${state}&limit=20&offset=${offset}`,
  );

export const moderateReview = (id: string, action: "hide" | "restore", reason: string) =>
  apiFetch<ModerationQueueItem>(`/moderation/reviews/${encodeURIComponent(id)}/${action}`, {
    method: "POST",
    json: { reason },
  });

export const dismissReport = (id: string, reason: string) =>
  apiFetch<ReviewReport>(`/moderation/reports/${encodeURIComponent(id)}/dismiss`, {
    method: "POST",
    json: { reason },
  });
