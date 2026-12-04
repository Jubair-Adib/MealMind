"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { RatingChip } from "@/components/catalog/badges";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { Skeleton } from "@/components/ui/skeleton";
import { getRecommendations } from "@/services/recommendations";
import type { RecommendationResponse } from "@/types/api";

/** Top three "best overall" picks (saved preferences when signed in, defaults otherwise). */
export function HomeTeaser() {
  const [data, setData] = useState<RecommendationResponse | null | "empty">(null);
  useEffect(() => {
    const controller = new AbortController();
    getRecommendations({ mode: "best_overall", limit: 3 }, controller.signal)
      .then((r) => setData(r.items.length ? r : "empty"))
      .catch(() => !controller.signal.aborted && setData("empty"));
    return () => controller.abort();
  }, []);
  if (data === "empty") return null;
  return (
    <section aria-labelledby="teaser-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="teaser-title" className="text-2xl font-bold">
          Recommended for you
        </h2>
        <Link
          href="/recommendations"
          className="text-sm font-semibold text-teal underline underline-offset-4"
        >
          See all and adjust
        </Link>
      </div>
      {data ? (
        <p className="mt-1 text-sm text-muted-foreground">
          {data.ranker.kind === "ml"
            ? "Ordered by the personalised model from your preferences."
            : "Ordered by the weighted formula from your preferences."}{" "}
          Budget Tk {data.context.budget_bdt}.
        </p>
      ) : null}
      {data === null ? (
        <div className="mt-4 space-y-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-20 rounded-md" />
          ))}
        </div>
      ) : (
        <ol className="mt-4 divide-y rounded-md border bg-card">
          {data.items.map((item) => (
            <li key={item.place.slug}>
              <Link
                href={`/places/${item.place.slug}`}
                className="grid grid-cols-[2rem_1fr_auto] items-center gap-x-3 gap-y-1 p-4 transition-colors hover:bg-muted/60 focus-visible:bg-muted/60 focus-visible:outline-none"
              >
                <span
                  className="row-span-2 font-display text-2xl font-extrabold text-muted-foreground tabular-nums"
                  aria-label={`Rank ${item.rank}`}
                >
                  {item.rank}
                </span>
                <span className="font-display text-lg leading-tight font-bold">
                  {item.place.name}
                </span>
                <PriceTicket
                  amount={item.place.prices.min_bdt}
                  prefix="from"
                  className="row-span-2 self-center"
                />
                <span className="flex flex-wrap items-center gap-x-3 text-sm text-muted-foreground">
                  <span>{item.place.category.name}</span>
                  {item.place.area ? <span>{item.place.area.name}</span> : null}
                  <RatingChip rating={item.place.rating} />
                </span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
