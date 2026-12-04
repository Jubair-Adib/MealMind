"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useLocation } from "@/components/location/location-provider";
import { ScoreBreakdown } from "@/components/recommendations/score-breakdown";
import { EXCLUSION_LABELS } from "@/lib/recommendation-format";
import { getPlaceScore } from "@/services/recommendations";
import type { PlaceScore } from "@/types/api";

/** "How this place matches you": the same score and explanation the ranking uses. */
export function PlaceMatch({ slug }: { slug: string }) {
  const { origin } = useLocation();
  const [score, setScore] = useState<PlaceScore | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    getPlaceScore(slug, { mode: "best_overall", origin }, controller.signal)
      .then(setScore)
      .catch(() => undefined);
    return () => controller.abort();
  }, [slug, origin]);
  if (!score?.item) return null;
  const item = score.item;
  return (
    <section
      aria-labelledby="match-heading"
      className="space-y-3 rounded-md border-2 border-ink bg-card p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="match-heading" className="text-xl font-bold">
          How it matches you
        </h2>
        <p className="text-sm">
          {score.eligible ? (
            <>
              <span
                className="ticket text-lg"
                aria-label={`${Math.round(item.score * 100)} out of 100 match`}
              >
                {Math.round(item.score * 100)}
                <span className="text-[0.6em] font-semibold">/100</span>
              </span>
              {score.rank ? (
                <span className="ml-2 text-muted-foreground">#{score.rank} for you</span>
              ) : null}
            </>
          ) : (
            <span className="text-muted-foreground">
              Not recommended right now:{" "}
              {EXCLUSION_LABELS[score.excluded_reason ?? ""] ?? score.excluded_reason}
            </span>
          )}
        </p>
      </div>
      <p className="text-sm text-muted-foreground">{item.explanation.summary}</p>
      <div className="flex flex-wrap gap-3 text-sm">
        <button
          type="button"
          className="font-semibold text-teal underline underline-offset-4"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
        >
          {open ? "Hide score breakdown" : "Show score breakdown"}
        </button>
        <Link
          href="/recommendations"
          className="font-semibold text-teal underline underline-offset-4"
        >
          More recommendations
        </Link>
      </div>
      {open ? <ScoreBreakdown components={item.components} explanation={item.explanation} /> : null}
    </section>
  );
}
