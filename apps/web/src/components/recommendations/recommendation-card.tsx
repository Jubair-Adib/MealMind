"use client";

import {
  Bookmark,
  ChevronDown,
  Footprints,
  MapPinCheck,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { DevDataBadge, RatingChip } from "@/components/catalog/badges";
import { CategoryMark } from "@/components/catalog/category-mark";
import { MLFactors } from "@/components/recommendations/ml-factors";
import { ScoreBreakdown } from "@/components/recommendations/score-breakdown";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { priceRangeLabel } from "@/lib/catalog-format";
import { formatDistance } from "@/lib/location";
import { cn } from "@/lib/utils";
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

const ML_CONFIDENCE: Record<NonNullable<RecommendationItem["ml"]>["confidence_label"], string> = {
  high: "Strong evidence",
  medium: "Some evidence",
  low: "Limited evidence",
};

const FEEDBACK: { kind: FeedbackKind; label: string }[] = [
  { kind: "visit_intent", label: "I'll go here" },
  { kind: "save", label: "Save" },
  { kind: "helpful", label: "Good pick" },
  { kind: "not_helpful", label: "Not for me" },
  { kind: "too_expensive", label: "Too expensive" },
  { kind: "too_far", label: "Too far" },
];

/**
 * One ranked place. `featured` (the top pick) shows the full reasoning and feedback; other
 * ranks are compact rows with one measured reason, expandable to the same full detail.
 */
export function RecommendationCard({
  item,
  runId,
  featured = true,
}: {
  item: RecommendationItem;
  runId: string | null;
  featured?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState<FeedbackKind | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { place, explanation, ml } = item;
  const confidence = CONFIDENCE[item.confidence_label];
  const panelId = `why-${place.slug}`;
  const match = ml ? ml.match : item.score;
  const ups = ml ? ml.factors.filter((f) => f.direction === "up").slice(0, 2) : [];
  const down = ml ? ml.factors.find((f) => f.direction === "down") : undefined;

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

  const feedbackControls = runId ? (
    sent ? (
      <span role="status" className="text-sm font-medium text-leaf">
        Thanks for the feedback.
      </span>
    ) : (
      <span className="flex flex-wrap gap-1.5" aria-label="Feedback">
        {FEEDBACK.map((f) => (
          <Button
            key={f.kind}
            type="button"
            size="sm"
            variant="outline"
            className="h-9 px-2.5 text-xs"
            onClick={() => feedback(f.kind)}
          >
            {f.kind === "helpful" ? <ThumbsUp className="size-3.5" aria-hidden="true" /> : null}
            {f.kind === "not_helpful" ? (
              <ThumbsDown className="size-3.5" aria-hidden="true" />
            ) : null}
            {f.kind === "visit_intent" ? (
              <MapPinCheck className="size-3.5" aria-hidden="true" />
            ) : null}
            {f.kind === "save" ? <Bookmark className="size-3.5" aria-hidden="true" /> : null}
            {f.label}
          </Button>
        ))}
      </span>
    )
  ) : null;

  const badges = (
    <>
      {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
      {ml ? (
        <Badge
          variant="outline"
          className="gap-1 border-teal/40 text-teal"
          title="Ordered by the personalised learned ranker"
        >
          <Sparkles className="size-3" aria-hidden="true" />
          ML-ranked
        </Badge>
      ) : null}
      <Badge
        variant="outline"
        title={
          ml
            ? `Rating evidence × inputs within the training range (${Math.round(ml.confidence * 100)}%).`
            : confidence.title
        }
        className={cn("text-muted-foreground", !featured && "max-sm:hidden")}
      >
        {ml ? ML_CONFIDENCE[ml.confidence_label] : confidence.label}
      </Badge>
    </>
  );

  const facts = (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <span className="text-muted-foreground">{place.category.name}</span>
      {place.area ? <span className="text-muted-foreground">{place.area.name}</span> : null}
      <RatingChip rating={place.rating} />
      <span className="font-medium">{priceRangeLabel(place.prices)}</span>
      {place.distance ? (
        <span className="inline-flex items-center gap-1">
          <Footprints className="size-3.5 text-muted-foreground" aria-hidden="true" />
          about {formatDistance(place.distance.straight_line_m)}, ~
          {place.distance.estimated_walk_minutes} min
          <span className="text-xs text-muted-foreground">(estimate)</span>
        </span>
      ) : null}
    </p>
  );

  const matchTag = (
    <div className="shrink-0 text-right">
      <p
        className={cn("ticket tabular-nums", featured ? "text-3xl" : "text-xl")}
        aria-label={`Match ${Math.round(match * 100)} out of 100`}
        title={
          ml
            ? "Personalised model score as a percentile of the places it was evaluated on"
            : "Weighted score"
        }
      >
        {Math.round(match * 100)}
      </p>
      <p className="mt-1 text-xs text-muted-foreground">{ml ? "ML match" : "match"}</p>
    </div>
  );

  const reasons = ml ? (
    <div className="space-y-1">
      {featured ? <p className="text-sm">{ml.summary}</p> : null}
      {featured ? <p className="text-sm font-semibold">Why it matches you</p> : null}
      <ul className={cn("text-sm text-muted-foreground", featured && "list-inside list-disc")}>
        {(featured ? ups : ups.slice(0, 1)).map((f) => (
          <li key={f.key}>
            <span className="text-foreground">{f.label}:</span> {f.detail}
          </li>
        ))}
        {down && featured ? (
          <li key={down.key}>
            <span className="text-foreground">Weaker on {down.label.toLowerCase()}:</span>{" "}
            {down.detail}
          </li>
        ) : null}
      </ul>
      <p className="text-xs text-muted-foreground">
        #{ml.weighted_rank} by the weighted formula,{" "}
        {ml.personalized ? "uses your earlier choices" : "from your preferences only"}
      </p>
    </div>
  ) : (
    <div className="space-y-1">
      <p className="text-sm">{explanation.summary}</p>
      {featured && explanation.reasons.length ? (
        <ul className="list-inside list-disc text-sm text-muted-foreground">
          {explanation.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
          {explanation.caution ? <li>{explanation.caution}</li> : null}
        </ul>
      ) : null}
    </div>
  );

  const details = open ? (
    <div id={panelId} className="mt-3 space-y-4 border-t pt-3">
      {ml ? <MLFactors ml={ml} /> : null}
      {ml ? <h4 className="text-sm font-semibold">Weighted formula breakdown</h4> : null}
      <ScoreBreakdown components={item.components} explanation={explanation} />
      {!featured ? feedbackControls : null}
    </div>
  ) : null;

  const toggle = (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      className="h-9 px-2 text-teal hover:text-teal"
      aria-expanded={open}
      aria-controls={panelId}
      onClick={() => setOpen((o) => !o)}
    >
      <ChevronDown
        className={`size-4 transition-transform duration-200 ${open ? "rotate-180" : ""}`}
        aria-hidden="true"
      />
      Why this place?
    </Button>
  );

  if (!featured) {
    return (
      <article
        className="rounded-(--radius-surface) border bg-card p-4 shadow-xs transition-shadow hover:shadow-sm"
        aria-labelledby={`title-${place.slug}`}
        data-testid="recommendation"
      >
        <div className="flex items-start gap-3 sm:gap-4">
          <span
            className="w-8 shrink-0 pt-0.5 text-center font-display text-2xl font-bold text-muted-foreground tabular-nums"
            aria-label={`Rank ${item.rank}`}
          >
            {item.rank}
          </span>
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <h3 id={`title-${place.slug}`} className="text-lg leading-tight font-bold">
                <Link href={`/places/${place.slug}`} className="hover:text-teal">
                  {place.name}
                </Link>
              </h3>
              {badges}
            </div>
            {facts}
            {reasons}
            {toggle}
          </div>
          {matchTag}
        </div>
        {error ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {error}
          </p>
        ) : null}
        {details}
      </article>
    );
  }

  return (
    <article
      className="rounded-2xl border-2 border-brand/30 bg-card p-5 shadow-sm sm:p-6"
      aria-labelledby={`title-${place.slug}`}
      data-testid="recommendation"
    >
      <p className="text-sm font-semibold text-teal">Top pick for you</p>
      <div className="mt-2 flex items-start gap-4">
        <CategoryMark slug={place.category.slug} className="size-12 max-sm:hidden" />
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="sr-only">Rank {item.rank}</span>
            <h3 id={`title-${place.slug}`} className="text-2xl leading-tight font-bold sm:text-3xl">
              <Link href={`/places/${place.slug}`} className="hover:text-teal">
                {place.name}
              </Link>
            </h3>
            {badges}
          </div>
          {facts}
        </div>
        {matchTag}
      </div>
      <div className="mt-4 border-t pt-4">{reasons}</div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {toggle}
        {feedbackControls}
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      ) : null}
      {details}
    </article>
  );
}
