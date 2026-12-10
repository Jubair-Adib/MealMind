"use client";

import { Star } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { getRecommendations } from "@/services/recommendations";
import type { RecommendationResponse } from "@/types/api";

const TODAY = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Dhaka",
  weekday: "long",
  day: "numeric",
  month: "long",
});

const noSubscribe = () => () => undefined;
const todayLabel = () => TODAY.format(new Date());
const serverToday = () => null;

/**
 * "Today's slip": the top three real "best overall" picks (saved preferences when signed in,
 * survey defaults otherwise), printed like a canteen slip with a dotted leader to each price.
 */
export function TodaysSlip() {
  const [data, setData] = useState<RecommendationResponse | null | "empty" | "error">(null);
  // Read in the browser only: prerendered HTML must not freeze a build-time date.
  const today = useSyncExternalStore(noSubscribe, todayLabel, serverToday);
  useEffect(() => {
    const controller = new AbortController();
    getRecommendations({ mode: "best_overall", limit: 3 }, controller.signal)
      .then((r) => setData(r.items.length ? r : "empty"))
      .catch(() => !controller.signal.aborted && setData("error"));
    return () => controller.abort();
  }, []);

  return (
    <section aria-labelledby="slip-title" className="receipt w-full max-w-[22rem] px-5 pt-5 pb-8">
      <div className="flex items-baseline justify-between gap-3 border-b border-dashed border-input/70 pb-3">
        <h2 id="slip-title" className="font-display text-lg font-bold">
          Today&apos;s picks
        </h2>
        <p className="min-h-4 text-xs text-muted-foreground">{today}</p>
      </div>

      {data === null ? (
        <div className="space-y-3 py-4" aria-label="Loading picks">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-9 rounded-md" />
          ))}
        </div>
      ) : data === "empty" || data === "error" ? (
        <p className="py-5 text-sm text-muted-foreground">
          {data === "empty"
            ? "No place fits the default budget yet."
            : "Picks could not be loaded right now."}{" "}
          <Link href="/places" className="font-semibold text-teal underline">
            Browse all places
          </Link>
        </p>
      ) : (
        <>
          <ol className="space-y-1 py-3">
            {data.items.map((item) => (
              <li key={item.place.slug}>
                <Link
                  href={`/places/${item.place.slug}`}
                  className="group -mx-2 flex items-baseline gap-2 rounded-md px-2 py-2 transition-colors hover:bg-muted/70 focus-visible:bg-muted/70"
                >
                  <span className="w-4 shrink-0 font-display text-sm font-bold text-muted-foreground tabular-nums">
                    {item.rank}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-2 block leading-snug font-semibold group-hover:text-teal">
                      {item.place.name}
                    </span>
                    <span className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                      <span>{item.place.category.name}</span>
                      {item.place.rating ? (
                        <span className="inline-flex items-center gap-0.5">
                          <Star className="size-3 fill-rating text-rating" aria-hidden="true" />
                          {item.place.rating.overall_mean.toFixed(1)}
                          <span className="sr-only"> out of 5 from</span> (
                          {item.place.rating.review_count})
                        </span>
                      ) : (
                        <span>No reviews yet</span>
                      )}
                    </span>
                  </span>
                  <span className="leader" aria-hidden="true" />
                  <span className="shrink-0 font-display font-bold tabular-nums">
                    {item.place.prices.min_bdt !== null ? (
                      <>
                        <span className="text-xs font-semibold text-muted-foreground">from </span>
                        Tk {item.place.prices.min_bdt}
                      </>
                    ) : (
                      <span className="text-xs font-semibold text-muted-foreground">
                        price unknown
                      </span>
                    )}
                  </span>
                </Link>
              </li>
            ))}
          </ol>
          <div className="flex items-end justify-between gap-3 border-t border-dashed border-input/70 pt-3 text-xs text-muted-foreground">
            <p>
              Ranked for a Tk {data.context.budget_bdt} budget by the{" "}
              {data.ranker.kind === "ml" ? "personalised model" : "weighted formula"}.
            </p>
            <Link
              href="/recommendations"
              className="shrink-0 font-semibold text-teal underline underline-offset-4"
            >
              See all picks
            </Link>
          </div>
        </>
      )}
    </section>
  );
}
