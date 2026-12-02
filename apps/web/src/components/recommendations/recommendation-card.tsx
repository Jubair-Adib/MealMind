"use client";

import { ChevronDown, Footprints, ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { DevDataBadge, RatingChip } from "@/components/catalog/badges";
import { ScoreBreakdown } from "@/components/recommendations/score-breakdown";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { priceRangeLabel } from "@/lib/catalog-format";
import { formatDistance } from "@/lib/location";
import { ApiError } from "@/services/api-client";
import { sendFeedback } from "@/services/recommendations";
import type { FeedbackKind, RecommendationItem } from "@/types/api";

const CONFIDENCE: Record<RecommendationItem["confidence_label"], { label: string; title: string }> =
  {
    high: { label: "Well reviewed", title: "Many ratings back this score." },
    medium: { label: "Some reviews", title: "A moderate number of ratings back this score." },
    low: {
      label: "Few or no reviews",
      title: "Little rating evidence: ratings use a typical value, so the score is uncertain.",
    },
  };

const FEEDBACK: { kind: FeedbackKind; label: string }[] = [
  { kind: "helpful", label: "Good pick" },
  { kind: "not_helpful", label: "Not for me" },
  { kind: "too_expensive", label: "Too expensive" },
  { kind: "too_far", label: "Too far" },
];

export function RecommendationCard({
  item,
  runId,
}: {
  item: RecommendationItem;
  runId: string | null;
}) {
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState<FeedbackKind | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { place, explanation } = item;
  const confidence = CONFIDENCE[item.confidence_label];
  const panelId = `why-${place.slug}`;

  async function feedback(kind: FeedbackKind) {
    if (!runId) return;
    setError(null);
    try {
      await sendFeedback(runId, place.slug, kind);
      setSent(kind);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send feedback.");
    }
  }

  return (
    <article
      className="animate-enter rounded-xl border bg-card p-4 sm:p-5"
      aria-labelledby={`title-${place.slug}`}
      data-testid="recommendation"
    >
      <div className="flex items-start gap-3">
        <span
          className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-semibold text-accent-foreground"
          aria-label={`Rank ${item.rank}`}
        >
          {item.rank}
        </span>
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 id={`title-${place.slug}`} className="font-semibold">
              <Link href={`/places/${place.slug}`} className="underline-offset-4 hover:underline">
                {place.name}
              </Link>
            </h3>
            {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
            <Badge variant="outline" title={confidence.title} className="text-muted-foreground">
              {confidence.label}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            {place.category.name}
            {place.area ? ` · ${place.area.name}` : ""}
          </p>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <RatingChip rating={place.rating} />
            <span className="font-medium">{priceRangeLabel(place.prices)}</span>
            {place.distance ? (
              <span className="inline-flex items-center gap-1">
                <Footprints className="size-3.5 text-muted-foreground" aria-hidden="true" />≈{" "}
                {formatDistance(place.distance.straight_line_m)} · ~
                {place.distance.estimated_walk_minutes} min
                <span className="text-xs text-muted-foreground">(estimate)</span>
              </span>
            ) : null}
          </p>
        </div>
        <div className="shrink-0 text-right">
          <p
            className="text-2xl font-semibold tabular-nums"
            aria-label={`Match ${Math.round(item.score * 100)} out of 100`}
          >
            {Math.round(item.score * 100)}
          </p>
          <p className="text-xs text-muted-foreground">match</p>
        </div>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
        <div className="h-full rounded-full bg-primary" style={{ width: `${item.score * 100}%` }} />
      </div>
      <p className="mt-3 text-sm">{explanation.summary}</p>
      {explanation.reasons.length ? (
        <ul className="mt-1 list-inside list-disc text-sm text-muted-foreground">
          {explanation.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
          {explanation.caution ? <li>{explanation.caution}</li> : null}
        </ul>
      ) : null}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-9 px-2"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((o) => !o)}
        >
          <ChevronDown
            className={`size-4 transition-transform ${open ? "rotate-180" : ""}`}
            aria-hidden="true"
          />
          Why this place?
        </Button>
        {runId ? (
          sent ? (
            <span role="status" className="text-xs text-muted-foreground">
              Thanks for the feedback.
            </span>
          ) : (
            <span className="flex flex-wrap gap-1" aria-label="Feedback">
              {FEEDBACK.map((f) => (
                <Button
                  key={f.kind}
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-8 px-2 text-xs"
                  onClick={() => feedback(f.kind)}
                >
                  {f.kind === "helpful" ? (
                    <ThumbsUp className="size-3.5" aria-hidden="true" />
                  ) : null}
                  {f.kind === "not_helpful" ? (
                    <ThumbsDown className="size-3.5" aria-hidden="true" />
                  ) : null}
                  {f.label}
                </Button>
              ))}
            </span>
          )
        ) : null}
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      ) : null}
      {open ? (
        <div id={panelId} className="mt-3 border-t pt-3">
          <ScoreBreakdown components={item.components} explanation={explanation} />
        </div>
      ) : null}
    </article>
  );
}
