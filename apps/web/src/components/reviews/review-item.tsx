"use client";

import { BadgeCheck, Flag, FlaskConical } from "lucide-react";
import { useState, type FormEvent } from "react";
import { StarDisplay } from "@/components/reviews/stars";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatDate } from "@/lib/catalog-format";
import { DIMENSIONS, REPORT_REASONS, authorBadge } from "@/lib/reviews-format";
import { ApiError } from "@/services/api-client";
import { reportReview } from "@/services/reviews";
import type { ReportReason, Review } from "@/types/api";

export function AuthorBadge({ review }: { review: Review }) {
  const badge = authorBadge(review);
  if (!badge) return null;
  if (badge.tone === "verified") {
    return (
      <Badge className="gap-1 bg-primary/10 text-primary hover:bg-primary/10">
        <BadgeCheck className="size-3.5" aria-hidden="true" /> {badge.label}
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      className="gap-1 text-muted-foreground"
      title="Synthetic data generated for demonstration or testing -- not a real student."
    >
      <FlaskConical className="size-3.5" aria-hidden="true" /> {badge.label}
    </Badge>
  );
}

export function ReviewItem({ review, canReport }: { review: Review; canReport: boolean }) {
  const [reporting, setReporting] = useState(false);
  const [reported, setReported] = useState(false);
  const scores = DIMENSIONS.filter((d) => review[d.field] !== null);
  return (
    <article className="space-y-2 py-4" aria-label={`Review by ${review.author.display_name}`}>
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-medium">{review.author.display_name}</span>
        <AuthorBadge review={review} />
        {review.is_own ? <Badge variant="secondary">Your review</Badge> : null}
      </header>
      <p className="flex flex-wrap items-center gap-x-2 text-sm">
        <StarDisplay value={review.rating_overall} />
        <span className="font-medium">{review.rating_overall}/5</span>
        <span className="text-muted-foreground">
          ·{" "}
          {review.visited_on
            ? `Visited ${formatDate(review.visited_on)}`
            : `Posted ${formatDate(review.created_at)}`}
          {review.edited ? " · edited" : ""}
        </span>
      </p>
      {scores.length ? (
        <ul className="flex flex-wrap gap-1.5" aria-label="Detailed ratings">
          {scores.map((d) => (
            <li key={d.key} className="rounded-full bg-muted px-2 py-0.5 text-xs">
              {d.label.replace(" (student impression)", "")} {review[d.field]}/5
            </li>
          ))}
        </ul>
      ) : null}
      {review.comment ? <p className="text-sm whitespace-pre-line">{review.comment}</p> : null}
      {canReport && !review.is_own ? (
        reported ? (
          <p role="status" className="text-xs text-muted-foreground">
            Thanks — moderators will look at this review.
          </p>
        ) : reporting ? (
          <ReportForm
            reviewId={review.id}
            onDone={() => {
              setReporting(false);
              setReported(true);
            }}
            onCancel={() => setReporting(false)}
          />
        ) : (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-9 px-2 text-muted-foreground"
            onClick={() => setReporting(true)}
          >
            <Flag className="size-3.5" aria-hidden="true" /> Report
          </Button>
        )
      ) : null}
    </article>
  );
}

function ReportForm({
  reviewId,
  onDone,
  onCancel,
}: {
  reviewId: string;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState<ReportReason>("spam");
  const [details, setDetails] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await reportReview(reviewId, reason, details.trim() || null);
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send the report.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      className="space-y-3 rounded-lg border bg-muted/40 p-3"
      aria-label="Report this review"
    >
      <fieldset className="space-y-1.5">
        <legend className="text-sm font-medium">Why are you reporting this review?</legend>
        {REPORT_REASONS.map((r) => (
          <label key={r.value} className="flex min-h-9 items-center gap-2 text-sm">
            <input
              type="radio"
              name={`reason-${reviewId}`}
              value={r.value}
              checked={reason === r.value}
              onChange={() => setReason(r.value)}
              className="size-4 accent-primary"
            />
            {r.label}
          </label>
        ))}
      </fieldset>
      <div className="space-y-1.5">
        <Label htmlFor={`details-${reviewId}`}>Details (optional)</Label>
        <Textarea
          id={`details-${reviewId}`}
          rows={2}
          maxLength={1000}
          value={details}
          onChange={(e) => setDetails(e.target.value)}
        />
      </div>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" size="sm" className="h-9" disabled={pending}>
          {pending ? "Sending…" : "Send report"}
        </Button>
        <Button type="button" size="sm" variant="ghost" className="h-9" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
