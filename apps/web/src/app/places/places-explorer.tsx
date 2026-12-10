"use client";

import { Footprints, List, Map as MapIcon, Search, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DevDataBadge, PlaceStatusBadge, RatingChip } from "@/components/catalog/badges";
import { CategoryMark } from "@/components/catalog/category-mark";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { useLocation } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import { MapConsent } from "@/components/map/map-consent";
import { PlaceMap, type MapPlace } from "@/components/map/place-map";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { formatBdt, priceRangeLabel, verificationLine } from "@/lib/catalog-format";
import {
  WALK_MINUTE_CHOICES,
  inServiceArea,
  roundCoordinate,
  formatDistance,
  walkLabel,
  type Origin,
} from "@/lib/location";
import { ApiError } from "@/services/api-client";
import {
  PAGE_SIZE,
  listAreas,
  listPlaceCategories,
  listMapPlaces,
  listPlaces,
  type PlaceQuery,
} from "@/services/catalog";
import type {
  Area,
  Category,
  DistanceInfo,
  PlaceListItem,
  PlaceListResponse,
  PlaceMapResponse,
  PlaceSort,
} from "@/types/api";

const BUDGET_PRESETS = [50, 80, 120];
const SORTS: { value: PlaceSort; label: string }[] = [
  { value: "nearest", label: "Nearest first" },
  { value: "name", label: "Name (A–Z)" },
  { value: "price_low", label: "Lowest price first" },
  { value: "recently_verified", label: "Recently verified" },
];

const selectClass =
  "h-10 w-full rounded-lg border border-input bg-background px-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm";

/** Default order: nearest first once a location is chosen, otherwise alphabetical. */
function effectiveSort(raw: string | null, origin: Origin | null): PlaceSort {
  const valid = SORTS.some((s) => s.value === raw) ? (raw as PlaceSort) : null;
  if (!valid) return origin ? "nearest" : "name";
  return valid === "nearest" && !origin ? "name" : valid;
}

function readWalk(params: URLSearchParams): number | undefined {
  const walk = Number(params.get("walk"));
  return (WALK_MINUTE_CHOICES as readonly number[]).includes(walk) ? walk : undefined;
}

function originKey(origin: Origin | null): string {
  if (!origin) return "none";
  if (origin.kind === "area") return `area:${origin.areaSlug ?? ""}`;
  return `${roundCoordinate(origin.latitude)},${roundCoordinate(origin.longitude)}`;
}

function readQuery(params: URLSearchParams, origin: Origin | null): PlaceQuery {
  const budget = Number(params.get("budget"));
  const page = Number(params.get("page"));
  return {
    q: params.get("q") ?? undefined,
    area: params.get("area") ?? undefined,
    category: params.get("category") ?? undefined,
    budget: Number.isInteger(budget) && budget > 0 ? budget : undefined,
    status: params.get("open") === "1" ? ["active"] : undefined,
    sort: effectiveSort(params.get("sort"), origin),
    page: Number.isInteger(page) && page > 1 ? page : 1,
    origin,
    maxWalkMinutes: origin ? readWalk(params) : undefined,
  };
}

type Result =
  | { key: string; kind: "ready"; data: PlaceListResponse }
  | { key: string; kind: "error"; message: string };

type MapResult =
  | { key: string; kind: "ready"; data: PlaceMapResponse }
  | { key: string; kind: "error"; message: string };

/** The map ignores paging, sorting and the view switch: only the filters change it. */
function mapFilterKey(params: URLSearchParams, origin: Origin | null): string {
  const filters = new URLSearchParams(params);
  for (const name of ["page", "sort", "view"]) filters.delete(name);
  filters.sort();
  return `${filters.toString()}#${originKey(origin)}`;
}

export function PlacesExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const { origin, setOrigin } = useLocation();
  const key = params.toString();
  const query = readQuery(params, origin);
  const view = params.get("view") === "map" ? "map" : "list";
  const requestKey = `${key}#${originKey(origin)}`;
  const [result, setResult] = useState<Result | null>(null);
  const [retry, setRetry] = useState(0);
  const [areas, setAreas] = useState<Area[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [draftQ, setDraftQ] = useState(query.q ?? "");
  const [draftBudget, setDraftBudget] = useState(query.budget ? String(query.budget) : "");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [pinMode, setPinMode] = useState(false);
  const [pinMessage, setPinMessage] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mapResult, setMapResult] = useState<MapResult | null>(null);
  const mapKey = `${mapFilterKey(params, origin)}#${retry}`;

  useEffect(() => {
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
    listPlaceCategories()
      .then(setCategories)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const resultKey = `${requestKey}#${retry}`;
    listPlaces(readQuery(new URLSearchParams(key), origin), controller.signal)
      .then((data) => setResult({ key: resultKey, kind: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof ApiError ? error.message : "Could not load food places.";
        setResult({ key: resultKey, kind: "error", message });
      });
    return () => controller.abort();
    // `requestKey` already encodes `key` and the rounded origin.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey, retry]);

  useEffect(() => {
    if (view !== "map") return;
    const controller = new AbortController();
    const resultKey = mapKey;
    listMapPlaces(readQuery(new URLSearchParams(key), origin), controller.signal)
      .then((data) => setMapResult({ key: resultKey, kind: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof ApiError ? error.message : "Could not load the map.";
        setMapResult({ key: resultKey, kind: "error", message });
      });
    return () => controller.abort();
    // `mapKey` encodes the filters, the rounded origin and the retry count.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, mapKey]);

  function update(changes: Record<string, string | undefined>) {
    const next = new URLSearchParams(params);
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    if (!("page" in changes)) next.delete("page");
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }

  const onPick = useCallback(
    (lat: number, lon: number) => {
      if (!inServiceArea(lat, lon)) {
        setPinMessage("That point is outside the area MealMind covers. Pick a point near campus.");
        return;
      }
      setPinMessage(null);
      setPinMode(false);
      setOrigin({
        kind: "pin",
        latitude: roundCoordinate(lat),
        longitude: roundCoordinate(lon),
        label: "Point picked on the map",
      });
    },
    [setOrigin],
  );

  function requestPin() {
    if (pinMode) {
      setPinMode(false);
      return;
    }
    setPinMode(true);
    setPinMessage(null);
    if (view !== "map") update({ view: "map", page: params.get("page") ?? undefined });
  }

  function onSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const budget = Number(draftBudget);
    update({
      q: draftQ.trim() || undefined,
      budget: Number.isInteger(budget) && budget > 0 ? String(budget) : undefined,
    });
  }

  const loading = !result || result.key !== `${requestKey}#${retry}`;
  const mapData = mapResult?.key === mapKey && mapResult.kind === "ready" ? mapResult.data : null;
  const mapError =
    mapResult?.key === mapKey && mapResult.kind === "error" ? mapResult.message : null;
  const hasFilters = Boolean(
    query.q || query.area || query.category || query.budget || query.status || query.maxWalkMinutes,
  );
  const activeFilters = [
    query.area,
    query.category,
    query.budget,
    query.status,
    query.maxWalkMinutes,
  ].filter(Boolean).length;
  const defaultSort: PlaceSort = origin ? "nearest" : "name";

  return (
    <div className="grid gap-6 lg:grid-cols-[20rem_minmax(0,1fr)] lg:items-start lg:gap-8">
      <form
        role="search"
        onSubmit={onSearch}
        className="space-y-4 lg:sticky lg:top-[calc(var(--header-h)+1rem)] lg:max-h-[calc(100dvh-var(--header-h)-2rem)] lg:overflow-y-auto lg:rounded-md lg:border lg:bg-card lg:p-4"
        aria-label="Search food places"
      >
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Label htmlFor="q" className="sr-only">
              Search places or dishes
            </Label>
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              id="q"
              type="search"
              value={draftQ}
              maxLength={100}
              onChange={(e) => setDraftQ(e.target.value)}
              placeholder="Search places or dishes, e.g. khichuri"
              className="h-11 pl-9"
            />
          </div>
          <Button type="submit" className="h-11">
            Search
          </Button>
        </div>

        <Button
          type="button"
          variant="outline"
          className="h-10 sm:hidden"
          aria-expanded={filtersOpen}
          aria-controls="filters"
          onClick={() => setFiltersOpen((open) => !open)}
        >
          <SlidersHorizontal className="size-4" aria-hidden="true" />
          {filtersOpen ? "Hide filters" : "Filters"}
          {activeFilters > 0 ? ` (${activeFilters})` : ""}
        </Button>
        <div
          id="filters"
          className={`${filtersOpen ? "grid" : "hidden"} gap-4 rounded-md border bg-card p-3 sm:grid sm:grid-cols-2 sm:border-0 sm:bg-transparent sm:p-0 lg:grid-cols-1`}
        >
          <div className="space-y-1.5">
            <Label htmlFor="budget">Budget (Tk per item)</Label>
            <div className="flex gap-2">
              <Input
                id="budget"
                inputMode="numeric"
                pattern="[0-9]*"
                value={draftBudget}
                onChange={(e) => setDraftBudget(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder="Any"
                className="h-10"
                aria-describedby="budget-hint"
              />
              <Button type="submit" variant="outline" className="h-10">
                Apply
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5" aria-label="Budget presets">
              {BUDGET_PRESETS.map((preset) => (
                <Button
                  key={preset}
                  type="button"
                  size="sm"
                  variant={query.budget === preset ? "default" : "outline"}
                  aria-pressed={query.budget === preset}
                  onClick={() => {
                    setDraftBudget(String(preset));
                    update({ budget: String(preset) });
                  }}
                >
                  ≤ {formatBdt(preset)}
                </Button>
              ))}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="area">Area</Label>
            <select
              id="area"
              className={selectClass}
              value={query.area ?? ""}
              onChange={(e) => update({ area: e.target.value || undefined })}
            >
              <option value="">All areas</option>
              {areas.map((a) => (
                <option key={a.slug} value={a.slug}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="category">Type</Label>
            <select
              id="category"
              className={selectClass}
              value={query.category ?? ""}
              onChange={(e) => update({ category: e.target.value || undefined })}
            >
              <option value="">All types</option>
              {categories.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="sort">Sort by</Label>
            <select
              id="sort"
              className={selectClass}
              value={query.sort}
              onChange={(e) =>
                update({ sort: e.target.value === defaultSort ? undefined : e.target.value })
              }
            >
              {SORTS.map((s) => (
                <option key={s.value} value={s.value} disabled={s.value === "nearest" && !origin}>
                  {s.value === "nearest" && !origin ? `${s.label} (choose a location)` : s.label}
                </option>
              ))}
            </select>
            <label className="flex min-h-10 items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4 accent-primary"
                checked={query.status !== undefined}
                onChange={(e) => update({ open: e.target.checked ? "1" : undefined })}
              />
              Hide temporarily closed places
            </label>
          </div>
        </div>
        <div className="grid gap-4 rounded-md border bg-card p-3 md:grid-cols-2 lg:grid-cols-1 lg:rounded-none lg:border-0 lg:border-t lg:bg-transparent lg:p-0 lg:pt-4">
          <LocationSelector
            areas={areas}
            onRequestPin={requestPin}
            pinActive={pinMode}
            idPrefix="explore"
          />
          <fieldset className="space-y-2" aria-describedby="walk-hint">
            <legend className="text-sm font-medium">Walking time (estimate)</legend>
            {origin ? (
              <div className="flex flex-wrap gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant={!query.maxWalkMinutes ? "default" : "outline"}
                  aria-pressed={!query.maxWalkMinutes}
                  disabled={!origin}
                  onClick={() => update({ walk: undefined })}
                >
                  Any
                </Button>
                {WALK_MINUTE_CHOICES.map((minutes) => (
                  <Button
                    key={minutes}
                    type="button"
                    size="sm"
                    variant={query.maxWalkMinutes === minutes ? "default" : "outline"}
                    aria-pressed={query.maxWalkMinutes === minutes}
                    disabled={!origin}
                    onClick={() => update({ walk: String(minutes) })}
                  >
                    ≤ {minutes} min
                  </Button>
                ))}
              </div>
            ) : null}
            <p id="walk-hint" className="text-xs text-muted-foreground">
              {origin
                ? "Walking times are estimates from straight-line distance (× 1.3 for streets, at about 4.5 km/h), not surveyed routes."
                : "Choose a location to filter by walking time and sort by distance."}
            </p>
          </fieldset>
          {pinMessage ? (
            <p role="alert" className="text-sm text-amber-800 md:col-span-2 dark:text-amber-300">
              {pinMessage}
            </p>
          ) : null}
        </div>
        <p
          id="budget-hint"
          className={`text-xs text-muted-foreground ${filtersOpen ? "" : "max-sm:hidden"}`}
        >
          Budget shows places with at least one available item at or under your amount. Items with
          unknown prices are never counted as within budget.
        </p>
      </form>

      <section aria-labelledby="results-heading" aria-busy={loading} className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 id="results-heading" className="sr-only">
            Results
          </h2>
          <div
            role="group"
            aria-label="Results view"
            className="ml-auto inline-flex rounded-lg border p-0.5"
          >
            <Button
              type="button"
              size="sm"
              variant={view === "list" ? "default" : "ghost"}
              aria-pressed={view === "list"}
              onClick={() => {
                setPinMode(false);
                update({ view: undefined, page: params.get("page") ?? undefined });
              }}
            >
              <List className="size-4" aria-hidden="true" /> List
            </Button>
            <Button
              type="button"
              size="sm"
              variant={view === "map" ? "default" : "ghost"}
              aria-pressed={view === "map"}
              onClick={() => update({ view: "map", page: params.get("page") ?? undefined })}
            >
              <MapIcon className="size-4" aria-hidden="true" /> Map
            </Button>
          </div>
        </div>
        {view === "map" ? (
          <MapConsent>
            <PlaceMap
              places={mapData ? mapPlaces(mapData.items) : []}
              selectedId={selectedId}
              onSelect={setSelectedId}
              origin={origin}
              onPick={pinMode ? onPick : undefined}
              label={
                pinMode
                  ? "Map of food places. Tap the map to set your starting point."
                  : "Map of all food places that match the filters"
              }
              className="h-[55vh] min-h-72 sm:h-96"
            />
          </MapConsent>
        ) : null}
        {view === "map" && mapError ? (
          <p className="text-sm text-destructive" role="alert">
            {mapError}{" "}
            <button type="button" className="underline" onClick={() => setRetry((r) => r + 1)}>
              Try again
            </button>
          </p>
        ) : null}
        {view === "map" && mapData ? (
          <MapNotes
            map={mapData}
            selected={mapData.items.find((p) => p.id === selectedId) ?? null}
            budget={query.budget}
          />
        ) : null}
        {loading ? (
          <ul className="divide-y rounded-lg border" aria-label="Loading results">
            {Array.from({ length: 4 }, (_, i) => (
              <li key={i} className="space-y-2 p-4">
                <Skeleton className="h-5 w-2/3" />
                <Skeleton className="h-4 w-1/3" />
                <Skeleton className="h-4 w-1/2" />
              </li>
            ))}
          </ul>
        ) : result.kind === "error" ? (
          <ErrorState message={result.message} onRetry={() => setRetry((r) => r + 1)} />
        ) : result.data.items.length === 0 ? (
          <EmptyState
            title="No places match"
            action={
              hasFilters ? (
                <Link
                  href={pathname}
                  className={buttonVariants({ variant: "outline", className: "h-10" })}
                >
                  Clear search and filters
                </Link>
              ) : null
            }
          >
            {query.maxWalkMinutes
              ? `Nothing within an estimated ${query.maxWalkMinutes}-minute walk. Try a longer walking time.`
              : query.budget
                ? "Try a higher budget — only items with a confirmed price can match."
                : "Try a different search, area or type."}
          </EmptyState>
        ) : (
          <ResultList
            data={result.data}
            budget={query.budget}
            onPage={(p) => update({ page: p > 1 ? String(p) : undefined })}
          />
        )}
      </section>
    </div>
  );
}

function ResultList({
  data,
  budget,
  onPage,
}: {
  data: PlaceListResponse;
  budget: number | undefined;
  onPage: (page: number) => void;
}) {
  const page = Math.floor(data.offset / PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground" role="status">
        {data.total} {data.total === 1 ? "place" : "places"}
        {budget ? ` with something at or under ${formatBdt(budget)}` : ""}
        {data.location?.max_walk_minutes
          ? ` within an estimated ${data.location.max_walk_minutes}-minute walk`
          : data.location
            ? ` within ${formatDistance(data.location.effective_radius_m)} (straight line)`
            : ""}
        {data.location
          ? ` · distances from ${data.location.area?.name ?? "your chosen point"}`
          : ""}
      </p>
      {data.location && data.location.places_without_location > 0 ? (
        <p className="text-xs text-muted-foreground">
          {data.location.places_without_location}{" "}
          {data.location.places_without_location === 1 ? "place has" : "places have"} no surveyed
          location yet, so {data.location.places_without_location === 1 ? "it is" : "they are"} not
          included while results are limited by distance. Clear the location to see every place.
        </p>
      ) : null}
      <ul className="space-y-3">
        {data.items.map((place) => (
          <li key={place.id}>
            <Link
              href={`/places/${place.slug}`}
              className="group grid grid-cols-[2.75rem_minmax(0,1fr)_auto] gap-x-3 rounded-xl border bg-card p-4 shadow-xs transition-all outline-none hover:-translate-y-0.5 hover:border-teal/40 hover:shadow-sm focus-visible:ring-3 focus-visible:ring-ring/40 sm:gap-x-4"
            >
              <CategoryMark slug={place.category.slug} className="row-span-3" />
              <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                <span className="font-display text-lg leading-tight font-bold group-hover:text-teal">
                  {place.name}
                </span>
                <PlaceStatusBadge status={place.status} />
                {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
              </div>
              <PriceTicket
                amount={place.prices.min_bdt}
                prefix="from"
                className="row-span-2 self-start"
              />
              <p className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-muted-foreground">
                <span>{place.category.name}</span>
                {place.area ? <span>{place.area.name}</span> : null}
              </p>
              <div className="col-span-2 mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
                <RatingChip rating={place.rating} />
                <span className="font-medium">{priceRangeLabel(place.prices)}</span>
                {place.within_budget_items !== null ? (
                  <span className="font-medium text-leaf">
                    {place.within_budget_items} {place.within_budget_items === 1 ? "item" : "items"}{" "}
                    within budget
                  </span>
                ) : null}
                {place.prices.unknown_price_items > 0 ? (
                  <span className="text-muted-foreground">
                    {place.prices.unknown_price_items} with unknown price
                  </span>
                ) : null}
                <span className="text-muted-foreground">
                  {verificationLine(place.verification_status, place.last_verified_at)}
                </span>
              </div>
              {data.location ? (
                <div className="col-span-2 col-start-2">
                  <DistanceLine distance={place.distance} />
                </div>
              ) : null}
            </Link>
          </li>
        ))}
      </ul>
      {pages > 1 ? (
        <nav aria-label="Pagination" className="flex items-center justify-between gap-2">
          <Button
            type="button"
            variant="outline"
            className="h-10"
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
          >
            Previous
          </Button>
          <span className="text-sm text-muted-foreground">
            Page {page} of {pages}
          </span>
          <Button
            type="button"
            variant="outline"
            className="h-10"
            disabled={page >= pages}
            onClick={() => onPage(page + 1)}
          >
            Next
          </Button>
        </nav>
      ) : null}
    </div>
  );
}

function DistanceLine({ distance }: { distance: DistanceInfo | null }) {
  return (
    <p className="mt-1 flex items-center gap-1.5 text-sm" data-testid="distance">
      <Footprints className="size-4 text-muted-foreground" aria-hidden="true" />
      {distance ? (
        <>
          <span>{walkLabel(distance)}</span>
          <span className="text-xs text-muted-foreground">(straight-line estimate)</span>
        </>
      ) : (
        <span className="text-muted-foreground">Location not surveyed yet — distance unknown</span>
      )}
    </p>
  );
}

function mapPlaces(items: PlaceListItem[]): MapPlace[] {
  return items.flatMap((p) =>
    p.latitude !== null && p.longitude !== null
      ? [
          {
            id: p.id,
            name: p.name,
            latitude: p.latitude,
            longitude: p.longitude,
            isSynthetic: p.is_synthetic,
            syntheticDataset: p.synthetic_dataset ?? null,
          },
        ]
      : [],
  );
}

function MapNotes({
  map,
  selected,
  budget,
}: {
  map: PlaceMapResponse;
  selected: PlaceListItem | null;
  budget: number | undefined;
}) {
  const missing = map.places_without_location;
  const synthetic = map.items.some((p) => p.is_synthetic);
  const hasDevFixture = map.items.some((p) => p.synthetic_dataset === "dev_fixture");
  const shown = map.items.length;
  return (
    <div className="space-y-2">
      {selected ? (
        <div className="rounded-lg border p-3" aria-live="polite" data-testid="map-preview">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{selected.name}</span>
            <PlaceStatusBadge status={selected.status} />
            {selected.is_synthetic ? <DevDataBadge dataset={selected.synthetic_dataset} /> : null}
          </div>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {selected.category.name}
            {selected.area ? ` · ${selected.area.name}` : ""} · {priceRangeLabel(selected.prices)}
            {budget && selected.within_budget_items !== null
              ? ` · ${selected.within_budget_items} within budget`
              : ""}
          </p>
          {selected.distance ? (
            <p className="mt-1 text-sm">
              {walkLabel(selected.distance)}{" "}
              <span className="text-xs text-muted-foreground">(straight-line estimate)</span>
            </p>
          ) : null}
          <Link
            href={`/places/${selected.slug}`}
            className={buttonVariants({ variant: "outline", size: "sm", className: "mt-2" })}
          >
            View details
          </Link>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Select a marker to preview a place.</p>
      )}
      <p className="text-xs text-muted-foreground">
        {map.truncated
          ? `The map shows the first ${shown} of ${map.total} matching places (A–Z). Narrow the filters to see the rest.`
          : `The map shows all ${shown} matching ${shown === 1 ? "place" : "places"}.`}
        {missing > 0
          ? ` ${missing} ${missing === 1 ? "place has" : "places have"} no surveyed location and ${missing === 1 ? "is" : "are"} not on the map.`
          : ""}
        {synthetic
          ? hasDevFixture
            ? " Grey dashed markers are synthetic development data, not real places."
            : " Grey dashed markers represent listed demonstration places."
          : ""}
      </p>
    </div>
  );
}
