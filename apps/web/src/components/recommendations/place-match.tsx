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
    <section aria-labelledby="match-heading" className="space-y-3 rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="match-heading" className="font-semibold">
          How it matches you
        </h2>
        <p className="text-sm">
          {score.eligible ? (
            <>
              <span className="text-xl font-semibold text-primary tabular-nums">
                {Math.round(item.score * 100)}
              </span>
              <span className="text-muted-foreground">
                {" "}
                / 100 match{score.rank ? ` · #${score.rank} for you` : ""}
              </span>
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
          className="font-medium text-primary underline-offset-4 hover:underline"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
        >
          {open ? "Hide score breakdown" : "Show score breakdown"}
        </button>
        <Link href="/recommendations" className="underline-offset-4 hover:underline">
          More recommendations
        </Link>
      </div>
      {open ? <ScoreBreakdown components={item.components} explanation={item.explanation} /> : null}
    </section>
  );
}
