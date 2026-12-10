"use client";

import {
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  Clock,
  Columns3,
  History,
  MapPin,
  Phone,
  PenLine,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { DevDataBadge, PlaceStatusBadge } from "@/components/catalog/badges";
import { CategoryMark } from "@/components/catalog/category-mark";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { NutritionFacts } from "@/components/catalog/nutrition-facts";
import { PlaceCrowd } from "@/components/crowd/place-crowd";
import { PlaceMatch } from "@/components/recommendations/place-match";
import { ReviewsSection } from "@/components/reviews/reviews-section";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { GettingThere } from "@/components/location/getting-there";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  SOURCE_LABELS,
  formatBdt,
  formatDate,
  priceRangeLabel,
  verificationLine,
} from "@/lib/catalog-format";
import { ApiError } from "@/services/api-client";
import {
  getMenu,
  getPlace,
  getPriceHistory,
  listFavorites,
  removeFavorite,
  saveFavorite,
  type PublicPrice,
} from "@/services/catalog";
import type { MenuItem, PlaceDetail } from "@/types/api";

type State =
  | { slug: string; kind: "ready"; place: PlaceDetail; menu: MenuItem[] }
  | { slug: string; kind: "missing" }
  | { slug: string; kind: "error"; message: string };

export function PlaceDetailView() {
  const params = useParams<{ slug: string }>();
  const slug = params.slug;
  const [state, setState] = useState<State | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([getPlace(slug, controller.signal), getMenu(slug, controller.signal)])
      .then(([place, menu]) => setState({ slug, kind: "ready", place, menu: menu.items }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) setState({ slug, kind: "missing" });
        else
          setState({
            slug,
            kind: "error",
            message: error instanceof ApiError ? error.message : "Could not load this place.",
          });
      });
    return () => controller.abort();
  }, [slug, attempt]);

  const back = (
    <Link
      href="/places"
      className="inline-flex min-h-10 items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="size-4" aria-hidden="true" /> All places
    </Link>
  );

  if (!state || state.slug !== slug) {
    return (
      <div className="mx-auto w-full max-w-6xl space-y-4 px-4 py-8" aria-busy="true">
        {back}
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }
  if (state.kind === "missing") {
    return (
      <div className="mx-auto w-full max-w-6xl space-y-4 px-4 py-8">
        {back}
        <EmptyState title="Place not found">
          It may have been removed or is not published yet.
        </EmptyState>
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <div className="mx-auto w-full max-w-6xl space-y-4 px-4 py-8">
        {back}
        <ErrorState message={state.message} onRetry={() => setAttempt((a) => a + 1)} />
      </div>
    );
  }

  const { place, menu } = state;
  return (
    <article>
      <header className="border-b bg-card">
        <div className="mx-auto w-full max-w-6xl px-4 pt-4 pb-6 sm:pb-8">
          {back}
          <div className="mt-2 flex items-start gap-4">
            <CategoryMark slug={place.category.slug} className="mt-1 size-14 max-sm:hidden" />
            <div className="min-w-0 flex-1 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-3xl leading-tight font-bold sm:text-4xl">{place.name}</h1>
                <PlaceStatusBadge status={place.status} />
                {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
              </div>
              <p className="flex flex-wrap gap-x-4 gap-y-1 text-muted-foreground">
                <span>{place.category.name}</span>
                {place.area ? <span>{place.area.name}</span> : null}
                {place.address ? <span>{place.address}</span> : null}
              </p>
            </div>
          </div>
          <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 sm:flex sm:flex-wrap sm:items-end">
            <div>
              <dt className="text-xs text-muted-foreground">Student rating</dt>
              <dd>
                <a href="#reviews" className="group inline-flex items-baseline gap-1.5 rounded-sm">
                  {place.rating ? (
                    <>
                      <span className="font-display text-3xl font-bold tabular-nums group-hover:text-teal">
                        {place.rating.overall_mean.toFixed(1)}
                      </span>
                      <span className="text-sm text-muted-foreground underline-offset-4 group-hover:underline">
                        from {place.rating.review_count}{" "}
                        {place.rating.review_count === 1 ? "review" : "reviews"}
                      </span>
                    </>
                  ) : (
                    <span className="text-sm text-muted-foreground underline-offset-4 group-hover:underline">
                      No reviews yet
                    </span>
                  )}
                </a>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Prices</dt>
              <dd className="mt-1 flex flex-wrap items-center gap-2">
                <PriceTicket
                  amount={place.prices.min_bdt}
                  label={priceRangeLabel(place.prices)}
                  className="text-lg"
                />
                <span className="text-sm text-muted-foreground">
                  {priceRangeLabel(place.prices)}
                </span>
              </dd>
            </div>
            <div className="col-span-2 sm:col-span-1">
              <dt className="text-xs text-muted-foreground">Menu</dt>
              <dd className="text-sm">
                {place.prices.known_price_items} priced{" "}
                {place.prices.known_price_items === 1 ? "item" : "items"}
                {place.prices.unknown_price_items > 0
                  ? `, ${place.prices.unknown_price_items} with unknown price`
                  : ""}
              </dd>
            </div>
            <div className="col-span-2 flex flex-wrap gap-2 sm:ml-auto">
              <SaveButton slug={place.slug} />
              <a
                href="#reviews"
                className="inline-flex h-10 items-center gap-1.5 rounded-md border border-input bg-card px-4 text-sm font-semibold hover:border-foreground/40"
              >
                <PenLine className="size-4" aria-hidden="true" /> Reviews
              </a>
              <Link
                href={`/compare?places=${encodeURIComponent(place.slug)}`}
                className="inline-flex h-10 items-center gap-1.5 rounded-md border border-input bg-card px-4 text-sm font-semibold hover:border-foreground/40"
              >
                <Columns3 className="size-4" aria-hidden="true" /> Compare
              </Link>
            </div>
          </dl>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-8 lg:grid-cols-12 lg:gap-x-12">
        <div className="min-w-0 lg:col-span-7 lg:row-start-1">
          <MenuSection items={menu} slug={place.slug} />
        </div>
        <div className="min-w-0 space-y-12 lg:col-span-7 lg:row-start-2">
          <ReviewsSection slug={place.slug} placeName={place.name} />
          <ObservationsSection place={place} />
        </div>
        <aside
          className="order-first min-w-0 space-y-10 lg:order-none lg:col-span-5 lg:col-start-8 lg:row-span-2 lg:row-start-1"
          aria-label="Plan your visit"
        >
          <PlaceMatch slug={place.slug} />
          <PlaceCrowd slug={place.slug} />
          <GettingThere place={place} />
          <section aria-labelledby="info-heading" className="space-y-3">
            <h2 id="info-heading" className="text-xl font-bold">
              About this place
            </h2>
            {place.description ? <p className="whitespace-pre-line">{place.description}</p> : null}
            <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
              {place.address ? (
                <>
                  <dt className="flex items-center gap-1.5 text-muted-foreground">
                    <MapPin className="size-4" aria-hidden="true" /> Address
                  </dt>
                  <dd>{place.address}</dd>
                </>
              ) : null}
              {place.opening_hours_note ? (
                <>
                  <dt className="flex items-center gap-1.5 text-muted-foreground">
                    <Clock className="size-4" aria-hidden="true" /> Hours
                  </dt>
                  <dd>{place.opening_hours_note}</dd>
                </>
              ) : null}
              {place.contact_phone ? (
                <>
                  <dt className="flex items-center gap-1.5 text-muted-foreground">
                    <Phone className="size-4" aria-hidden="true" /> Phone
                  </dt>
                  <dd>
                    <a
                      className="underline-offset-4 hover:underline"
                      href={`tel:${place.contact_phone.replace(/[^0-9+]/g, "")}`}
                    >
                      {place.contact_phone}
                    </a>
                  </dd>
                </>
              ) : null}
              <dt className="text-muted-foreground">Checked</dt>
              <dd>{verificationLine(place.verification_status, place.last_verified_at)}</dd>
              <dt className="text-muted-foreground">Source</dt>
              <dd>
                {SOURCE_LABELS[place.data_source]}, updated {formatDate(place.updated_at)}
              </dd>
            </dl>
          </section>
        </aside>
      </div>
    </article>
  );
}

function SaveButton({ slug }: { slug: string }) {
  const { me } = useAuth();
  const [saved, setSaved] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    if (!me) return;
    let cancelled = false;
    listFavorites()
      .then((items) => !cancelled && setSaved(items.some((p) => p.slug === slug)))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [me, slug]);
  if (!me) return null;
  async function toggle() {
    setBusy(true);
    setMessage(null);
    try {
      if (saved) await removeFavorite(slug);
      else await saveFavorite(slug);
      setSaved(!saved);
      setMessage(saved ? "Removed from saved places." : "Saved to your places.");
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Could not update saved places.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <span className="inline-flex items-center gap-2">
      <Button
        type="button"
        variant={saved ? "default" : "outline"}
        aria-pressed={saved === true}
        disabled={busy || saved === null}
        onClick={toggle}
      >
        {saved ? (
          <BookmarkCheck className="size-4" aria-hidden="true" />
        ) : (
          <Bookmark className="size-4" aria-hidden="true" />
        )}
        {saved ? "Saved" : "Save place"}
      </Button>
      {message ? (
        <span role="status" className="text-sm text-muted-foreground">
          {message}
        </span>
      ) : null}
    </span>
  );
}

function MenuSection({ items, slug }: { items: MenuItem[]; slug: string }) {
  const groups = new Map<string, MenuItem[]>();
  for (const item of items) {
    const name = item.meal_category?.name ?? "Other";
    groups.set(name, [...(groups.get(name) ?? []), item]);
  }
  return (
    <section aria-labelledby="menu-heading" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="menu-heading" className="text-2xl font-bold">
          Menu and prices
        </h2>
        <p className="text-sm text-muted-foreground">
          Checked = confirmed by the MealMind team; reported = not yet confirmed.
        </p>
      </div>
      {items.length === 0 ? (
        <EmptyState title="No menu collected yet">
          The MealMind team has not recorded this menu yet.
        </EmptyState>
      ) : (
        [...groups.entries()].map(([group, groupItems]) => (
          <div key={group} className="space-y-1.5">
            <h3 className="font-sans text-sm font-semibold text-muted-foreground">{group}</h3>
            <ul className="divide-y rounded-(--radius-surface) border bg-card">
              {groupItems.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 p-3 sm:p-4"
                >
                  <div className="min-w-0 flex-1">
                    <p
                      className={
                        item.is_available ? "font-medium" : "font-medium text-muted-foreground"
                      }
                    >
                      {item.name}
                    </p>
                    {item.description ? (
                      <p className="text-sm text-muted-foreground">{item.description}</p>
                    ) : null}
                    <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                      {!item.is_available ? (
                        <Badge variant="secondary">Not available now</Badge>
                      ) : null}
                      {item.is_vegetarian !== null && item.dietary_info_source ? (
                        <span>
                          {item.is_vegetarian ? "Vegetarian" : "Not vegetarian"} (per{" "}
                          {SOURCE_LABELS[item.dietary_info_source].toLowerCase()})
                        </span>
                      ) : null}
                      {item.dietary_notes ? <span>{item.dietary_notes}</span> : null}
                      {item.nutrition ? (
                        <NutritionFacts nutrition={item.nutrition} compact />
                      ) : null}
                      {item.price_bdt !== null ? <PriceHistory slug={slug} item={item} /> : null}
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    {item.price_bdt !== null ? (
                      <>
                        <p className="font-display text-xl leading-none font-bold tabular-nums">
                          {formatBdt(item.price_bdt)}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {item.price_status === "verified" ? "Checked" : "Reported"}{" "}
                          {formatDate(item.price_observed_at)}
                        </p>
                      </>
                    ) : (
                      <p className="text-sm text-muted-foreground">Price unknown</p>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
    </section>
  );
}

function PriceHistory({ slug, item }: { slug: string; item: MenuItem }) {
  const [open, setOpen] = useState(false);
  const [prices, setPrices] = useState<PublicPrice[] | null | "error">(null);
  const panelId = `prices-${item.id}`;
  async function toggle() {
    const next = !open;
    setOpen(next);
    if (next && prices === null) {
      try {
        setPrices((await getPriceHistory(slug, item.id)).prices);
      } catch {
        setPrices("error");
      }
    }
  }
  return (
    <>
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-controls={panelId}
        className="inline-flex min-h-8 items-center gap-1 rounded-sm text-xs font-semibold text-teal underline-offset-4 hover:underline"
      >
        <History className="size-3.5" aria-hidden="true" />
        {open ? "Hide price history" : "Price history"}
        <span className="sr-only"> for {item.name}</span>
      </button>
      {open ? (
        <div id={panelId} className="basis-full rounded-sm bg-muted px-2 py-1.5 text-foreground">
          {prices === null ? (
            <p className="text-xs text-muted-foreground">Loading…</p>
          ) : prices === "error" ? (
            <p role="alert" className="text-xs text-destructive">
              Could not load the price history.
            </p>
          ) : (
            <ol
              className="flex flex-wrap gap-x-5 gap-y-1 text-xs"
              aria-label={`Price history for ${item.name}`}
            >
              {prices.map((p, i) => (
                <li
                  key={`${p.observed_at}-${i}`}
                  className={p.is_current ? "font-semibold" : "text-muted-foreground"}
                >
                  {formatBdt(p.price_bdt)} on {formatDate(p.observed_at)}
                  {p.verification_status === "verified" ? ", checked" : ", reported"}
                  {p.is_current ? " (current)" : ""}
                </li>
              ))}
            </ol>
          )}
        </div>
      ) : null}
    </>
  );
}

function YesNo({ label, value }: { label: string; value: boolean | null }) {
  if (value === null) return null;
  return (
    <li>
      {label}: {value ? "yes" : "no"}
    </li>
  );
}

function ObservationsSection({ place }: { place: PlaceDetail }) {
  const obs = place.observations;
  const latest = obs.recent[0];
  return (
    <section aria-labelledby="obs-heading" className="space-y-2">
      <h2 id="obs-heading" className="text-2xl font-bold">
        Team field observations
      </h2>
      <p className="text-sm text-muted-foreground">
        Recorded on site by the MealMind data team using a simple checklist. These are not student
        ratings and not an official hygiene inspection.
        {place.is_synthetic
          ? " For this fictional place they are synthetic demonstration data."
          : ""}
      </p>
      {obs.count === 0 ? (
        <p className="text-sm">No field observations recorded yet.</p>
      ) : (
        <div className="space-y-2 rounded-lg border p-3 text-sm">
          <p>
            {obs.count} {obs.count === 1 ? "visit" : "visits"}, latest{" "}
            {formatDate(obs.latest_observed_at)}
          </p>
          {obs.hygiene_rating_mean !== null ? (
            <p>
              Hygiene checklist: {obs.hygiene_rating_mean.toFixed(1)} / 5 (from{" "}
              {obs.hygiene_rating_count} {obs.hygiene_rating_count === 1 ? "visit" : "visits"})
            </p>
          ) : (
            <p>Hygiene: not assessed</p>
          )}
          {obs.environment_rating_mean !== null ? (
            <p>
              Environment checklist: {obs.environment_rating_mean.toFixed(1)} / 5 (from{" "}
              {obs.environment_rating_count}{" "}
              {obs.environment_rating_count === 1 ? "visit" : "visits"})
            </p>
          ) : null}
          {latest ? (
            <ul className="list-inside list-disc text-muted-foreground">
              <YesNo label="Handwashing available" value={latest.handwashing_available} />
              <YesNo label="Drinking water visible" value={latest.drinking_water_visible} />
              <YesNo label="Seating" value={latest.seating_available} />
              <YesNo label="Shaded or indoor" value={latest.shaded_or_indoor} />
            </ul>
          ) : null}
        </div>
      )}
    </section>
  );
}
