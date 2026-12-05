"use client";

import { Droplet, Dumbbell, Flame, Leaf, Salad, Wallet, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { NutritionFacts } from "@/components/catalog/nutrition-facts";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import { HEALTHY_PAGE, getHealthyItems } from "@/services/nutrition";
import type { HealthTag, HealthyItem, HealthyItemsResponse, HealthySort } from "@/types/api";

export const TAGS: { id: HealthTag; label: string; icon: LucideIcon }[] = [
  { id: "high_protein", label: "High protein", icon: Dumbbell },
  { id: "low_calorie", label: "Low calorie", icon: Flame },
  { id: "vegetarian", label: "Vegetarian", icon: Leaf },
  { id: "less_oily", label: "Less oily", icon: Droplet },
  { id: "balanced", label: "Balanced meal", icon: Salad },
  { id: "budget_protein", label: "Budget protein", icon: Wallet },
];
const TAG_LABEL = Object.fromEntries(TAGS.map((t) => [t.id, t.label])) as Record<HealthTag, string>;

const SORTS: { id: HealthySort; label: string }[] = [
  { id: "price", label: "Cheapest first" },
  { id: "protein", label: "Most protein" },
  { id: "calories", label: "Fewest calories" },
  { id: "protein_per_taka", label: "Most protein per taka" },
];

function useSettled<T>(value: T, ms = 400): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}

export function HealthyFood() {
  const [filters, setFilters] = useState<HealthTag[]>([]);
  const [budgetText, setBudgetText] = useState("");
  const budgetSettled = useSettled(budgetText);
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [sort, setSort] = useState<HealthySort>("price");
  const [pages, setPages] = useState(1);
  const [attempt, setAttempt] = useState(0);
  const budget =
    /^\d+$/.test(budgetSettled) && Number(budgetSettled) >= 10 ? Number(budgetSettled) : undefined;
  const key = JSON.stringify([filters, budget ?? null, verifiedOnly, sort, attempt]);
  const [result, setResult] = useState<{ key: string; pages: HealthyItemsResponse[] } | null>(null);
  const [error, setError] = useState<{ key: string; message: string } | null>(null);

  // First page whenever the query changes; "Show more" appends the next page.
  useEffect(() => {
    const ctrl = new AbortController();
    const [f, b, v, s] = JSON.parse(key) as [HealthTag[], number | null, boolean, HealthySort];
    const page = result?.key === key ? result.pages.length : 0;
    if (page >= pages) return;
    getHealthyItems(
      { filters: f, budget: b ?? undefined, verifiedOnly: v, sort: s, offset: page * HEALTHY_PAGE },
      ctrl.signal,
    )
      .then((data) => {
        if (ctrl.signal.aborted || !data) return;
        setResult((r) => ({ key, pages: r?.key === key ? [...r.pages, data] : [data] }));
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError({ key, message: e instanceof ApiError ? e.message : "Could not load the list." });
      });
    return () => ctrl.abort();
    // `result` is read only to know how many pages are loaded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, pages]);

  function toggle(tag: HealthTag) {
    setPages(1);
    setFilters((list) =>
      list.includes(tag)
        ? list.filter((t) => t !== tag)
        : TAGS.map((t) => t.id).filter((t) => t === tag || list.includes(t)),
    );
  }

  const current = result?.key === key ? result.pages : null;
  const first = current?.[0] ?? result?.pages[0];
  const items = current?.flatMap((p) => p.items) ?? [];
  const failed = error?.key === key ? error.message : null;
  const loading = !failed && current === null;

  return (
    <div className="space-y-6">
      <section aria-labelledby="healthy-filters" className="space-y-4">
        <h2 id="healthy-filters" className="sr-only">
          Filters
        </h2>
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {TAGS.map(({ id, label, icon: Icon }) => {
            const on = filters.includes(id);
            return (
              <li key={id}>
                <button
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(id)}
                  className={cn(
                    "flex h-full w-full items-start gap-3 rounded-lg border bg-card p-3 text-left transition-colors hover:border-foreground/40 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                    on && "border-teal bg-teal/5",
                  )}
                >
                  <Icon
                    className={cn("mt-0.5 size-5 shrink-0", on ? "text-teal" : "text-leaf")}
                    aria-hidden="true"
                  />
                  <span className="min-w-0">
                    <span className="block font-semibold">{label}</span>
                    {first ? (
                      <span className="block text-xs text-muted-foreground">{first.rules[id]}</span>
                    ) : null}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        <div className="flex flex-wrap items-end gap-4 rounded-lg border bg-card p-4">
          <div className="space-y-1.5">
            <Label htmlFor="healthy-budget">Budget (Tk)</Label>
            <Input
              id="healthy-budget"
              inputMode="numeric"
              placeholder="Any price"
              value={budgetText}
              onChange={(e) => {
                setPages(1);
                setBudgetText(e.target.value.replace(/\D/g, "").slice(0, 4));
              }}
              className="h-10 w-32"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="healthy-sort">Sort</Label>
            <select
              id="healthy-sort"
              value={sort}
              onChange={(e) => {
                setPages(1);
                setSort(e.target.value as HealthySort);
              }}
              className="block h-10 rounded-md border border-input bg-card px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/40"
            >
              {SORTS.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
          <label className="flex min-h-10 items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-teal"
              checked={verifiedOnly}
              onChange={(e) => {
                setPages(1);
                setVerifiedOnly(e.target.checked);
              }}
            />
            Verified nutrition only
          </label>
        </div>
      </section>

      <section aria-labelledby="healthy-results" aria-busy={loading} className="space-y-3">
        <h2 id="healthy-results" className="text-lg font-semibold">
          {current
            ? `${current[0]!.total} ${current[0]!.total === 1 ? "item" : "items"}${
                filters.length
                  ? `: ${filters.map((f) => TAG_LABEL[f].toLowerCase()).join(" + ")}`
                  : ""
              }`
            : "Items"}
        </h2>
        {failed ? (
          <ErrorState message={failed} onRetry={() => setAttempt((a) => a + 1)} />
        ) : current === null ? (
          <Skeleton className="h-64 w-full rounded-lg" />
        ) : items.length === 0 ? (
          <EmptyState title="Nothing matches these filters">
            {current[0]!.items_with_nutrition === 0
              ? "No menu item has recorded nutrition yet."
              : "Try fewer filters or a higher budget. Only items with recorded nutrition are listed."}
          </EmptyState>
        ) : (
          <>
            <ul className="grid gap-3 md:grid-cols-2">
              {items.map((item) => (
                <li key={item.id}>
                  <HealthyCard item={item} />
                </li>
              ))}
            </ul>
            {items.length < current[0]!.total ? (
              <Button
                type="button"
                variant="outline"
                className="h-10"
                disabled={pages > current.length}
                onClick={() => setPages(current.length + 1)}
              >
                Show more
              </Button>
            ) : null}
          </>
        )}
        <p className="text-xs text-muted-foreground">
          Values are per serving and labelled as an estimate (calculated from a cited table or
          recipe) or verified (measured or checked first-hand). Items without recorded nutrition
          never match a nutrition filter. A general guide, not medical or dietary advice.
        </p>
      </section>
    </div>
  );
}

function HealthyCard({ item }: { item: HealthyItem }) {
  return (
    <article className="flex h-full flex-col gap-3 rounded-lg border bg-card p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold break-words">{item.name}</h3>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
            <Link href={`/places/${item.place.slug}`} className="break-words hover:underline">
              {item.place.name}
            </Link>
            {item.place.area_name ? <span>· {item.place.area_name}</span> : null}
            {item.place.synthetic_dataset ? (
              <DevDataBadge dataset={item.place.synthetic_dataset} />
            ) : null}
          </p>
        </div>
        <PriceTicket amount={item.price_bdt} className="shrink-0" />
      </div>
      <NutritionFacts nutrition={item.nutrition} />
      <ul className="mt-auto flex flex-wrap gap-1.5" aria-label="Matches">
        {item.tags.map((t) => (
          <li key={t} className="rounded-sm bg-leaf/10 px-1.5 py-0.5 text-xs font-medium text-leaf">
            {TAG_LABEL[t]}
          </li>
        ))}
        {item.protein_per_taka !== null ? (
          <li className="px-1 py-0.5 text-xs text-muted-foreground">
            {(item.protein_per_taka * 10).toFixed(1)} g protein per Tk 10
          </li>
        ) : null}
      </ul>
    </article>
  );
}
