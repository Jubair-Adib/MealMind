"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { AuthorBadge } from "@/components/reviews/review-item";
import { StarDisplay } from "@/components/reviews/stars";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { formatDateTime } from "@/lib/format";
import { REPORT_REASONS, REVIEW_STATUS_LABELS } from "@/lib/reviews-format";
import { ApiError } from "@/services/api-client";
import { dismissReport, listModerationQueue, moderateReview } from "@/services/reviews";
import type { ModerationQueueItem, Page } from "@/types/api";

const REASON_LABEL = Object.fromEntries(REPORT_REASONS.map((r) => [r.value, r.label]));
const ACTION_LABEL: Record<string, string> = {
  hide_review: "Hidden",
  restore_review: "Restored",
  dismiss_report: "Report dismissed",
};

type Tab = "open" | "hidden";

export function ModerationQueue() {
  const [tab, setTab] = useState<Tab>("open");
  const [version, setVersion] = useState(0);
  const key = `${tab}#${version}`;
  const [result, setResult] = useState<
    { key: string; page: Page<ModerationQueueItem> } | { key: string; error: string } | null
  >(null);

  useEffect(() => {
    let cancelled = false;
    listModerationQueue(tab)
      .then((page) => !cancelled && setResult({ key, page }))
      .catch(
        (e: unknown) =>
          !cancelled &&
          setResult({
            key,
            error: e instanceof ApiError ? e.message : "Could not load the moderation queue.",
          }),
      );
    return () => {
      cancelled = true;
    };
  }, [tab, key]);

  const load = useCallback(() => setVersion((v) => v + 1), []);
  const current = result && result.key === key ? result : null;
  const page = current && "page" in current ? current.page : null;
  const error = current && "error" in current ? current.error : null;

  return (
    <div className="space-y-4">
      <div role="tablist" aria-label="Queue" className="inline-flex rounded-lg border p-0.5">
        {(["open", "hidden"] as const).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={`h-9 rounded-md px-3 text-sm transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ${tab === t ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted"}`}
          >
            {t === "open" ? "Needs review" : "Hidden reviews"}
          </button>
        ))}
      </div>
      {error ? (
        <ErrorState message={error} onRetry={load} />
      ) : page === null ? (
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : page.items.length === 0 ? (
        <EmptyState title={tab === "open" ? "Nothing to review" : "No hidden reviews"}>
          {tab === "open"
            ? "Reported or held reviews will appear here."
            : "Reviews you hide can be restored from here."}
        </EmptyState>
      ) : (
        <ul className="space-y-3" aria-label="Moderation queue">
          {page.items.map((item) => (
            <QueueCard key={item.review.id} item={item} onDone={load} />
          ))}
        </ul>
      )}
    </div>
  );
}

function QueueCard({ item, onDone }: { item: ModerationQueueItem; onDone: () => void }) {
  const { review } = item;
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const id = `reason-${review.id}`;

  async function act(run: () => Promise<unknown>) {
    if (reason.trim().length < 3) {
      setError("Write a short reason (at least 3 characters). It is shown in the audit trail.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await run();
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  return (
    <li
      className="space-y-3 rounded-(--radius-surface) border bg-card p-4"
      aria-label={`Review of ${review.place.name}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Link
          href={`/places/${review.place.slug}#reviews`}
          className="font-medium underline-offset-4 hover:underline"
        >
          {review.place.name}
        </Link>
        <Badge variant="outline">{REVIEW_STATUS_LABELS[review.status]}</Badge>
        <span className="text-xs text-muted-foreground">
          {item.report_count} {item.report_count === 1 ? "report" : "reports"} in total
        </span>
      </div>
      <div className="space-y-1 rounded-lg bg-muted/50 p-3 text-sm">
        <p className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{review.author.display_name}</span>
          <AuthorBadge review={review} />
          <StarDisplay value={review.rating_overall} /> {review.rating_overall}/5
        </p>
        <p className="whitespace-pre-line">
          {review.comment ?? <em className="text-muted-foreground">No comment</em>}
        </p>
      </div>
      {item.open_reports.length ? (
        <ul className="space-y-1 text-sm" aria-label="Open reports">
          {item.open_reports.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{REASON_LABEL[r.reason] ?? r.reason}</span>
              {r.details ? <span className="text-muted-foreground">— {r.details}</span> : null}
              <span className="text-xs text-muted-foreground">{formatDateTime(r.created_at)}</span>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                className="h-8"
                disabled={pending}
                onClick={() => act(() => dismissReport(r.id, reason.trim()))}
              >
                Dismiss report
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {item.history.length ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">
            Moderation history ({item.history.length})
          </summary>
          <ol className="mt-2 space-y-1">
            {item.history.map((h) => (
              <li key={h.id}>
                <span className="font-medium">{ACTION_LABEL[h.action] ?? h.action}</span> by{" "}
                {h.moderator_display_name ?? "a moderator"} · {formatDateTime(h.created_at)} —{" "}
                {h.reason}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
      <div className="space-y-1.5">
        <Label htmlFor={id}>Reason for your decision</Label>
        <Textarea
          id={id}
          rows={2}
          maxLength={1000}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </div>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {review.status === "hidden" || review.status === "pending" ? (
          <Button
            type="button"
            className="h-10"
            disabled={pending}
            onClick={() => act(() => moderateReview(review.id, "restore", reason.trim()))}
          >
            Restore review
          </Button>
        ) : null}
        {review.status !== "hidden" ? (
          <Button
            type="button"
            variant="destructive"
            className="h-10"
            disabled={pending}
            onClick={() => act(() => moderateReview(review.id, "hide", reason.trim()))}
          >
            Hide review
          </Button>
        ) : null}
      </div>
    </li>
  );
}
