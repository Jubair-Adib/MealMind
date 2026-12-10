"use client";

import { Check, Plus, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { CategoryMark } from "@/components/catalog/category-mark";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { useLocation } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { EXCLUSION_LABELS } from "@/lib/recommendation-format";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import { getPlace, listAreas, listPlaces } from "@/services/catalog";
import { getComparison } from "@/services/recommendations";
import type {
  Area,
  CompareEntry,
  CompareResponse,
  CompareRow,
  PlaceListItem,
  RecommendationItem,
} from "@/types/api";

export const MAX_PLACES = 3;

const ROWS: { key: CompareRow; label: string; hint?: string }[] = [
  { key: "price", label: "Typical price", hint: "Middle item within your budget" },
  { key: "walk", label: "Walking time", hint: "Estimate from straight-line distance" },
  { key: "quality", label: "Taste", hint: "Students' food-quality ratings" },
  { key: "hygiene", label: "Hygiene", hint: "Student impressions, not an inspection" },
  { key: "environment", label: "Environment", hint: "Seating, space, noise" },
  { key: "reviews", label: "Reviews", hint: "Published student reviews" },
  { key: "match", label: "Match score", hint: "Same score as your recommendations" },
];

function component(item: RecommendationItem, key: string) {
  return item.components.find((c) => c.key === key);
}

export function typicalPrice(item: RecommendationItem): number | null {
  const c = component(item, "price");
  const value = c?.status === "observed" ? c.details.typical_price_bdt : null;
  return typeof value === "number" ? value : null;
}

function studentRating(item: RecommendationItem, key: string): { mean: number; count: number } {
  const d = component(item, key)?.details ?? {};
  const count = typeof d.student_count === "number" ? d.student_count : 0;
  const mean = typeof d.student_mean === "number" ? d.student_mean : 0;
  return { mean, count };
}

const pct = (score: number) => `${Math.round(score * 100)}%`;

function joinNames(names: string[]): string {
  return names.length <= 1
    ? (names[0] ?? "")
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/** Plain-language summary of the comparison (the trade-off, then what the budget excludes). */
export function comparisonSummary(data: CompareResponse): string[] {
  const name = (slug: string) =>
    data.places.find((p) => p.item.place.slug === slug)?.item.place.name ?? slug;
  const out: string[] = [];
  const top = data.best.match?.length === 1 ? data.best.match[0]! : null;
  if (top) {
    const topEntry = data.places.find((p) => p.item.place.slug === top)!;
    const others = new Map<string, string[]>();
    for (const [row, word] of [
      ["price", "cheaper"],
      ["walk", "closer"],
    ] as const) {
      for (const slug of data.best[row] ?? []) {
        if (slug !== top) others.set(slug, [...(others.get(slug) ?? []), word]);
      }
    }
    let sentence = `${name(top)} has the best match score (${pct(topEntry.item.score)})`;
    if (others.size > 0) {
      const parts = [...others].map(([slug, words]) => `${name(slug)} is ${words.join(" and ")}`);
      sentence += `, but ${joinNames(parts)}`;
    } else {
      const wins = (["price", "walk"] as const).filter((r) => data.best[r]?.includes(top));
      if (wins.length > 0) {
        sentence += ` and is also the ${wins.map((r) => (r === "price" ? "cheapest" : "closest")).join(" and ")}`;
      }
    }
    out.push(`${sentence}.`);
  }
  const left = data.places.filter((p) => !p.eligible);
  for (const p of left) {
    const reason = EXCLUSION_LABELS[p.excluded_reason ?? ""] ?? p.excluded_reason;
    out.push(
      p.excluded_reason === "over_budget"
        ? `A Tk ${data.context.budget_bdt} budget excludes ${p.item.place.name}: ${reason}.`
        : `${p.item.place.name} is not recommended right now: ${reason}.`,
    );
  }
  return out;
}

function useSettled<T>(value: T, ms = 400): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}

export function PlaceComparison() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const slugs = [
    ...new Set(
      (params.get("places") ?? "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ].slice(0, MAX_PLACES);
  const { origin } = useLocation();
  const [areas, setAreas] = useState<Area[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  const [budgetText, setBudgetText] = useState("");
  const budget = useSettled(budgetText);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ key: string; data: CompareResponse } | null>(null);
  const [error, setError] = useState<{ key: string; message: string } | null>(null);

  const budgetValue = /^\d+$/.test(budget) && Number(budget) >= 10 ? Number(budget) : undefined;
  const key = JSON.stringify([slugs, origin?.label ?? null, budgetValue ?? null, attempt]);

  useEffect(() => {
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
  }, []);

  // Names for places added from a link (e.g. "Compare" on a place page) before any comparison.
  const unnamed = slugs.filter((s) => !names[s]).join(",");
  useEffect(() => {
    if (!unnamed) return;
    const ctrl = new AbortController();
    for (const slug of unnamed.split(",")) {
      getPlace(slug, ctrl.signal)
        .then((p) => {
          // An aborted request can resolve without a body.
          if (!ctrl.signal.aborted && p) setNames((n) => ({ ...n, [p.slug]: p.name }));
        })
        .catch(() => undefined);
    }
    return () => ctrl.abort();
  }, [unnamed]);

  useEffect(() => {
    const [chosen] = JSON.parse(key) as [string[]];
    if (chosen.length < 2) return;
    const ctrl = new AbortController();
    getComparison(chosen, { mode: "best_overall", origin, budget: budgetValue }, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted && data) setResult({ key, data });
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError({
          key,
          message: e instanceof ApiError ? e.message : "Could not compare these places.",
        });
      });
    return () => ctrl.abort();
    // `key` captures slugs, origin, budget and retries.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  function setSlugs(next: string[]) {
    const query = next.length ? `?places=${next.map(encodeURIComponent).join(",")}` : "";
    router.replace(`${pathname}${query}`, { scroll: false });
  }

  function add(place: PlaceListItem) {
    setNames((n) => ({ ...n, [place.slug]: place.name }));
    if (!slugs.includes(place.slug) && slugs.length < MAX_PLACES) setSlugs([...slugs, place.slug]);
  }

  const failed = error?.key === key ? error.message : null;
  const data = slugs.length >= 2 ? result?.data : undefined;
  const loading = slugs.length >= 2 && !failed && result?.key !== key;
  // Keep the column order the student chose.
  const columns =
    data && data.places.every((p) => slugs.includes(p.item.place.slug))
      ? slugs
          .map((s) => data.places.find((p) => p.item.place.slug === s))
          .filter((p): p is CompareEntry => p !== undefined)
      : [];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <section
          aria-labelledby="compare-pick"
          className="space-y-3 rounded-(--radius-surface) border bg-card p-4"
        >
          <h2 id="compare-pick" className="font-semibold">
            Places ({slugs.length}/{MAX_PLACES})
          </h2>
          {slugs.length > 0 ? (
            <ul className="flex flex-wrap gap-2" aria-label="Chosen places">
              {slugs.map((slug) => (
                <li
                  key={slug}
                  className="inline-flex items-center gap-1 rounded-md border bg-muted/40 py-1 pr-1 pl-3 text-sm"
                >
                  {names[slug] ?? slug}
                  <button
                    type="button"
                    onClick={() => setSlugs(slugs.filter((s) => s !== slug))}
                    className="inline-flex size-8 items-center justify-center rounded-md hover:bg-muted"
                    aria-label={`Remove ${names[slug] ?? slug}`}
                  >
                    <X className="size-4" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          {slugs.length < MAX_PLACES ? (
            <PlaceSearch exclude={slugs} onAdd={add} />
          ) : (
            <p className="text-sm text-muted-foreground">
              Three places is the most. Remove one to add another.
            </p>
          )}
        </section>
        <section
          aria-label="Your situation"
          className="space-y-4 rounded-(--radius-surface) border bg-card p-4"
        >
          <LocationSelector areas={areas} idPrefix="cmp" />
          <div className="space-y-1.5">
            <Label htmlFor="compare-budget">Budget (Tk)</Label>
            <Input
              id="compare-budget"
              inputMode="numeric"
              placeholder="Your saved budget"
              value={budgetText}
              onChange={(e) => setBudgetText(e.target.value.replace(/\D/g, "").slice(0, 4))}
              className="h-10 max-w-40"
            />
          </div>
        </section>
      </div>

      <section aria-labelledby="compare-result" aria-busy={loading} className="space-y-4">
        <h2 id="compare-result" className="sr-only">
          Comparison
        </h2>
        {slugs.length < 2 ? (
          <EmptyState title="Choose at least two places">
            Search above and add two or three canteens, cafés or stalls to see them side by side.
          </EmptyState>
        ) : failed ? (
          <ErrorState message={failed} onRetry={() => setAttempt((a) => a + 1)} />
        ) : !data || columns.length === 0 ? (
          <Skeleton className="h-96 w-full rounded-lg" />
        ) : (
          <div className={cn("space-y-4 transition-opacity", loading && "opacity-60")}>
            <ComparisonTable data={data} columns={columns} />
            <div className="space-y-1 rounded-lg border-l-4 border-teal bg-card p-4" role="status">
              {comparisonSummary(data).map((line) => (
                <p key={line}>{line}</p>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              Budget Tk {data.context.budget_bdt}
              {data.context.origin.area ? `, from ${data.context.origin.area.name}` : ""}. Ratings
              are student averages with the number of ratings in brackets; “Best” takes the number
              of ratings into account, so a few high ratings count less than many. Hygiene is what
              students observed, not an official inspection. Walking times are estimates from
              straight-line distance, not a surveyed route.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}

function PlaceSearch({
  exclude,
  onAdd,
}: {
  exclude: string[];
  onAdd: (place: PlaceListItem) => void;
}) {
  const [text, setText] = useState("");
  const q = useSettled(text.trim(), 300);
  const [found, setFound] = useState<{ q: string; items: PlaceListItem[] } | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    listPlaces({ q: q || undefined }, ctrl.signal)
      .then((page) => {
        if (!ctrl.signal.aborted && page) setFound({ q, items: page.items });
      })
      .catch(() => undefined);
    return () => ctrl.abort();
  }, [q]);

  const items = (found?.items ?? []).filter((p) => !exclude.includes(p.slug)).slice(0, 5);
  return (
    <div className="space-y-2">
      <Label htmlFor="compare-search">Add a place</Label>
      <Input
        id="compare-search"
        type="search"
        placeholder="Search by name, e.g. canteen"
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="h-10"
      />
      {found ? (
        items.length > 0 ? (
          <ul className="divide-y rounded-md border" aria-label="Search results">
            {items.map((p) => (
              <li key={p.slug} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium break-words">{p.name}</span>
                  <span className="block text-muted-foreground">
                    {p.category.name}
                    {p.area ? ` · ${p.area.name}` : ""}
                  </span>
                </span>
                <Button
                  type="button"
                  variant="outline"
                  className="h-9"
                  onClick={() => onAdd(p)}
                  aria-label={`Add ${p.name}`}
                >
                  <Plus className="size-4" aria-hidden="true" /> Add
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">No places match “{found.q}”.</p>
        )
      ) : null}
    </div>
  );
}

function Best({ children, best }: { children: ReactNode; best: boolean }) {
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      {children}
      {best ? (
        <span className="inline-flex items-center gap-0.5 rounded-sm bg-leaf/10 px-1.5 text-xs font-semibold text-leaf">
          <Check className="size-3" aria-hidden="true" />
          Best
        </span>
      ) : null}
    </span>
  );
}

function cell(row: CompareRow, entry: CompareEntry, hasOrigin: boolean): ReactNode {
  const item = entry.item;
  switch (row) {
    case "price": {
      const price = typicalPrice(item);
      if (price === null) return <span className="text-muted-foreground">No confirmed prices</span>;
      if (component(item, "price")?.details.items_within_budget === 0) {
        return (
          <span>
            <PriceTicket amount={price} muted label={`Cheapest item Tk ${price}`} />
            <span className="block text-xs text-muted-foreground">cheapest item, over budget</span>
          </span>
        );
      }
      return <PriceTicket amount={price} />;
    }
    case "walk": {
      const minutes = item.place.distance?.estimated_walk_minutes;
      return minutes === undefined ? (
        <span className="text-muted-foreground">
          {hasOrigin ? "Location not surveyed" : "Choose a starting point"}
        </span>
      ) : (
        `about ${minutes} min`
      );
    }
    case "quality":
    case "hygiene":
    case "environment": {
      const { mean, count } = studentRating(item, row);
      return count === 0 ? (
        <span className="text-muted-foreground">No ratings yet</span>
      ) : (
        <span>
          <span className="font-semibold tabular-nums">{mean.toFixed(1)}/5</span>{" "}
          <span className="text-muted-foreground">({count})</span>
        </span>
      );
    }
    case "reviews":
      return item.place.rating ? (
        <span className="tabular-nums">
          {item.place.rating.review_count}{" "}
          <span className="text-muted-foreground">
            · {item.place.rating.overall_mean.toFixed(1)}/5 overall
          </span>
        </span>
      ) : (
        <span className="text-muted-foreground">None yet</span>
      );
    case "match":
      return entry.eligible ? (
        <span>
          <span className="ticket text-base">{pct(item.score)}</span>
          {entry.rank ? (
            <span className="block text-xs text-muted-foreground">#{entry.rank} for you</span>
          ) : null}
        </span>
      ) : (
        <span className="text-muted-foreground">
          Left out: {EXCLUSION_LABELS[entry.excluded_reason ?? ""] ?? entry.excluded_reason}
        </span>
      );
  }
}

function ComparisonTable({ data, columns }: { data: CompareResponse; columns: CompareEntry[] }) {
  return (
    <div className="relative overflow-x-auto rounded-(--radius-surface) border bg-card">
      <table className="w-full table-fixed border-collapse text-sm">
        <caption className="sr-only">
          {columns.map((c) => c.item.place.name).join(" compared with ")}
        </caption>
        <colgroup>
          <col className="w-0 sm:w-44" />
          {columns.map((c) => (
            <col key={c.item.place.slug} />
          ))}
        </colgroup>
        <thead>
          <tr className="border-b align-top">
            <th
              scope="col"
              className="text-left font-medium text-muted-foreground max-sm:sr-only sm:p-3"
            >
              Factor
            </th>
            {columns.map((c) => {
              const place = c.item.place;
              return (
                <th key={place.slug} scope="col" className="p-2 text-left font-normal sm:p-3">
                  <CategoryMark slug={place.category.slug} className="mb-2 max-sm:size-9" />
                  <Link
                    href={`/places/${place.slug}`}
                    className="block font-semibold break-words hover:underline"
                  >
                    {place.name}
                  </Link>
                  <span className="block text-xs break-words text-muted-foreground">
                    {place.category.name}
                    {place.area ? ` · ${place.area.name}` : ""}
                  </span>
                  {place.synthetic_dataset ? (
                    <span className="mt-1 block">
                      <DevDataBadge dataset={place.synthetic_dataset} />
                    </span>
                  ) : null}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row) => (
            <Fragment key={row.key}>
              <tr className="sm:hidden" aria-hidden="true">
                <td colSpan={columns.length + 1} className="px-2 pt-3 text-xs font-semibold">
                  {row.label}
                </td>
              </tr>
              <tr className="border-b align-top last:border-b-0">
                <th scope="row" className="text-left font-medium max-sm:sr-only sm:p-3">
                  {row.label}
                  {row.hint ? (
                    <span className="block text-xs font-normal text-muted-foreground">
                      {row.hint}
                    </span>
                  ) : null}
                </th>
                {columns.map((c) => (
                  <td key={c.item.place.slug} className="p-2 break-words sm:p-3">
                    <Best best={data.best[row.key]?.includes(c.item.place.slug) ?? false}>
                      {cell(row.key, c, data.context.origin.source !== "none")}
                    </Best>
                  </td>
                ))}
              </tr>
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
