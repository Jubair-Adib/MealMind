"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DevDataBadge, RatingChip } from "@/components/catalog/badges";
import { CategoryMark } from "@/components/catalog/category-mark";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/services/api-client";
import { listFavorites, removeFavorite } from "@/services/catalog";
import type { PlaceListItem } from "@/types/api";

export function SavedPlaces() {
  const [items, setItems] = useState<PlaceListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listFavorites()
      .then((data) => {
        if (cancelled) return;
        setError(null);
        setItems(data);
      })
      .catch((e: unknown) => {
        if (!cancelled)
          setError(e instanceof ApiError ? e.message : "Could not load saved places.");
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  async function remove(place: PlaceListItem) {
    try {
      await removeFavorite(place.slug);
      setItems((list) => (list ?? []).filter((p) => p.slug !== place.slug));
      setStatus(`Removed ${place.name} from saved places.`);
    } catch (e) {
      setStatus(e instanceof ApiError ? e.message : "Could not remove the place.");
    }
  }

  if (error) return <ErrorState message={error} onRetry={() => setAttempt((a) => a + 1)} />;
  if (items === null) return <Skeleton className="h-40 w-full rounded-md" />;
  const notice = status ? (
    <p role="status" className="text-sm text-muted-foreground">
      {status}
    </p>
  ) : null;
  if (items.length === 0) {
    return (
      <div className="space-y-3">
        {notice}
        <EmptyState
          title="No saved places yet"
          action={
            <Link href="/places" className={buttonVariants({ className: "h-10" })}>
              Explore places
            </Link>
          }
        >
          Open a place and choose “Save place” to keep it here.
        </EmptyState>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {notice}
      <ul className="divide-y rounded-(--radius-surface) border bg-card">
        {items.map((place) => (
          <li key={place.id} className="flex items-center gap-3 p-4">
            <CategoryMark slug={place.category.slug} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  href={`/places/${place.slug}`}
                  className="font-display text-lg font-bold hover:text-teal"
                >
                  {place.name}
                </Link>
                {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
              </div>
              <p className="flex flex-wrap gap-x-3 text-sm text-muted-foreground">
                <span>{place.category.name}</span>
                {place.area ? <span>{place.area.name}</span> : null}
                <RatingChip rating={place.rating} />
              </p>
            </div>
            <PriceTicket amount={place.prices.min_bdt} prefix="from" className="max-sm:hidden" />
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label={`Remove ${place.name}`}
              onClick={() => remove(place)}
            >
              Remove
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
