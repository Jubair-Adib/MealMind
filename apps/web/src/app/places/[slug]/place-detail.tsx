"use client";

import { ArrowLeft, Clock, MapPin, Phone } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { DevDataBadge, PlaceStatusBadge, RatingChip } from "@/components/catalog/badges";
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
import { getMenu, getPlace } from "@/services/catalog";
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
      <div className="space-y-4" aria-busy="true">
        {back}
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }
  if (state.kind === "missing") {
    return (
      <div className="space-y-4">
        {back}
        <EmptyState title="Place not found">
          It may have been removed or is not published yet.
        </EmptyState>
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <div className="space-y-4">
        {back}
        <ErrorState message={state.message} onRetry={() => setAttempt((a) => a + 1)} />
      </div>
    );
  }

  const { place, menu } = state;
  return (
    <article className="space-y-8">
      <header className="space-y-3">
        {back}
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">{place.name}</h1>
          <PlaceStatusBadge status={place.status} />
          {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
        </div>
        <p className="text-muted-foreground">
          {place.category.name}
          {place.area ? ` · ${place.area.name}` : ""}
        </p>
        <p className="flex flex-wrap items-center gap-x-2 text-sm">
          <a href="#reviews" className="rounded underline-offset-4 hover:underline">
            <RatingChip rating={place.rating} />
          </a>
          <span aria-hidden="true" className="text-muted-foreground">
            ·
          </span>
          <span className="font-medium">{priceRangeLabel(place.prices)}</span>
          <span className="text-muted-foreground">
            {" "}
            · {place.prices.known_price_items} priced{" "}
            {place.prices.known_price_items === 1 ? "item" : "items"}
            {place.prices.unknown_price_items > 0
              ? `, ${place.prices.unknown_price_items} with unknown price`
              : ""}
          </span>
        </p>
      </header>

      <PlaceMatch slug={place.slug} />

      <section aria-labelledby="info-heading" className="space-y-3">
        <h2 id="info-heading" className="text-lg font-semibold">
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
          <dt className="text-muted-foreground">Information</dt>
          <dd>
            {verificationLine(place.verification_status, place.last_verified_at)} · Source:{" "}
            {SOURCE_LABELS[place.data_source]} · Updated {formatDate(place.updated_at)}
          </dd>
        </dl>
      </section>

      <GettingThere place={place} />
      <MenuSection items={menu} />
      <ReviewsSection slug={place.slug} placeName={place.name} />
      <ObservationsSection place={place} />
    </article>
  );
}

function MenuSection({ items }: { items: MenuItem[] }) {
  const groups = new Map<string, MenuItem[]>();
  for (const item of items) {
    const name = item.meal_category?.name ?? "Other";
    groups.set(name, [...(groups.get(name) ?? []), item]);
  }
  return (
    <section aria-labelledby="menu-heading" className="space-y-3">
      <h2 id="menu-heading" className="text-lg font-semibold">
        Menu and prices
      </h2>
      {items.length === 0 ? (
        <EmptyState title="No menu collected yet">
          The MealMind team has not recorded this menu yet.
        </EmptyState>
      ) : (
        [...groups.entries()].map(([group, groupItems]) => (
          <div key={group} className="space-y-1">
            <h3 className="text-sm font-semibold text-muted-foreground">{group}</h3>
            <ul className="divide-y rounded-lg border">
              {groupItems.map((item) => (
                <li key={item.id} className="flex items-start justify-between gap-3 p-3">
                  <div className="min-w-0">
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
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {!item.is_available ? (
                        <Badge variant="secondary">Not available now</Badge>
                      ) : null}
                      {item.is_vegetarian !== null && item.dietary_info_source ? (
                        <Badge variant="outline">
                          {item.is_vegetarian ? "Vegetarian" : "Not vegetarian"} (per{" "}
                          {SOURCE_LABELS[item.dietary_info_source].toLowerCase()})
                        </Badge>
                      ) : null}
                      {item.dietary_notes ? (
                        <Badge variant="outline">{item.dietary_notes}</Badge>
                      ) : null}
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    {item.price_bdt !== null ? (
                      <>
                        <p className="font-semibold tabular-nums">{formatBdt(item.price_bdt)}</p>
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
      <h2 id="obs-heading" className="text-lg font-semibold">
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
