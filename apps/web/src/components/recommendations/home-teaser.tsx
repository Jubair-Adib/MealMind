"use client";

import { Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { RatingChip } from "@/components/catalog/badges";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { priceRangeLabel } from "@/lib/catalog-format";
import { getRecommendations } from "@/services/recommendations";
import type { RecommendationItem } from "@/types/api";

/** Top three "best overall" picks (saved preferences when signed in, defaults otherwise). */
export function HomeTeaser() {
  const [items, setItems] = useState<RecommendationItem[] | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    getRecommendations({ mode: "best_overall", limit: 3 }, controller.signal)
      .then((r) => setItems(r.items))
      .catch(() => !controller.signal.aborted && setItems([]));
    return () => controller.abort();
  }, []);
  if (items !== null && items.length === 0) return null;
  return (
    <section aria-labelledby="teaser-title" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 id="teaser-title" className="flex items-center gap-2 text-lg font-semibold">
          <Sparkles className="size-5 text-primary" aria-hidden="true" /> Recommended for you
        </h2>
        <Link
          href="/recommendations"
          className={buttonVariants({ variant: "outline", className: "h-10" })}
        >
          See all and adjust
        </Link>
      </div>
      {items === null ? (
        <div className="grid gap-3 sm:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : (
        <ol className="grid gap-3 sm:grid-cols-3">
          {items.map((item) => (
            <li key={item.place.slug}>
              <Link
                href={`/places/${item.place.slug}`}
                className="block h-full rounded-xl border bg-card p-4 transition-colors hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
              >
                <span className="flex items-baseline justify-between gap-2">
                  <span className="font-medium">{item.place.name}</span>
                  <span className="text-sm font-semibold text-primary tabular-nums">
                    {Math.round(item.score * 100)}
                  </span>
                </span>
                <span className="mt-0.5 block text-xs text-muted-foreground">
                  {item.place.category.name}
                  {item.place.area ? ` · ${item.place.area.name}` : ""}
                </span>
                <span className="mt-2 flex flex-wrap gap-x-3 text-sm">
                  <RatingChip rating={item.place.rating} />
                  <span>{priceRangeLabel(item.place.prices)}</span>
                </span>
                <span className="mt-2 block text-xs text-muted-foreground">
                  {item.explanation.summary}
                </span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
