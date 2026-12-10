"use client";

import {
  Building2,
  Footprints,
  Gem,
  GraduationCap,
  TrendingUp,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { useLocation } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { formatDistance } from "@/lib/location";
import { ApiError } from "@/services/api-client";
import { listAreas } from "@/services/catalog";
import { getCampusPicks } from "@/services/recommendations";
import type {
  Area,
  CampusPick,
  CampusPicksResponse,
  CampusSection,
  CampusSectionKey,
} from "@/types/api";

const ICONS: Record<CampusSectionKey, LucideIcon> = {
  department_popular: GraduationCap,
  hall_popular: Building2,
  near_department: Users,
  trending_near_you: TrendingUp,
  hidden_gems: Gem,
};

function useSettled<T>(value: T, ms = 400): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}

export function CampusPicks() {
  const { status, me } = useAuth();
  const { origin } = useLocation();
  const [areas, setAreas] = useState<Area[]>([]);
  const [budgetText, setBudgetText] = useState("");
  const budgetSettled = useSettled(budgetText);
  const [attempt, setAttempt] = useState(0);
  const budget =
    /^\d+$/.test(budgetSettled) && Number(budgetSettled) >= 10 ? Number(budgetSettled) : undefined;
  const originKey = origin
    ? origin.kind === "area"
      ? `area:${origin.areaSlug}`
      : `${origin.latitude.toFixed(4)},${origin.longitude.toFixed(4)}`
    : "none";
  const key = `${originKey}|${budget ?? ""}|${attempt}|${me?.user.id ?? ""}`;
  const [result, setResult] = useState<{ key: string; data: CampusPicksResponse } | null>(null);
  const [error, setError] = useState<{ key: string; message: string } | null>(null);
  const signedIn = status === "authenticated" && me !== null;

  useEffect(() => {
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!signedIn) return;
    const ctrl = new AbortController();
    getCampusPicks({ origin, budget }, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted && data) setResult({ key, data });
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError({
          key,
          message: e instanceof ApiError ? e.message : "Could not load your picks.",
        });
      });
    return () => ctrl.abort();
    // `key` encodes every input.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, signedIn]);

  if (status === "loading") return <Skeleton className="h-72 w-full rounded-lg" />;
  if (!signedIn) {
    return (
      <EmptyState
        title="Sign in to see your campus picks"
        action={
          <Link href="/login?next=%2Fcampus" className="text-sm font-medium text-teal underline">
            Sign in
          </Link>
        }
      >
        Picks use the department and hall in your profile.
      </EmptyState>
    );
  }

  const current = result?.key === key ? result.data : null;
  const data = current ?? result?.data ?? null;
  const failed = error?.key === key ? error.message : null;
  const needsProfile = data && (!data.department || !data.hall);

  return (
    <div className="grid gap-8 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <aside
        className="space-y-5 self-start rounded-(--radius-surface) border bg-card p-4"
        aria-label="Your start and budget"
      >
        <LocationSelector areas={areas} idPrefix="campus" />
        <div className="space-y-1.5">
          <Label htmlFor="campus-budget">Budget per item (Tk)</Label>
          <Input
            id="campus-budget"
            inputMode="numeric"
            placeholder={String(data?.context.budget_bdt ?? 80)}
            value={budgetText}
            onChange={(e) => setBudgetText(e.target.value.replace(/\D/g, "").slice(0, 4))}
            className="h-10 w-32"
          />
        </div>
        {data ? (
          <p className="text-xs text-muted-foreground">
            Budget Tk {data.context.budget_bdt} · walking limit {data.context.max_walk_minutes} min
            (estimate). Both are hard limits: a popular place outside them is never shown.
          </p>
        ) : null}
      </aside>

      <div className="min-w-0 space-y-8" aria-busy={!current && !failed}>
        {failed ? (
          <ErrorState message={failed} onRetry={() => setAttempt((a) => a + 1)} />
        ) : !data ? (
          <Skeleton className="h-72 w-full rounded-lg" />
        ) : (
          <>
            {needsProfile ? (
              <p className="rounded-(--radius-surface) border bg-card p-4 text-sm">
                Add your{" "}
                {!data.department && !data.hall
                  ? "department and hall"
                  : !data.department
                    ? "department"
                    : "hall"}{" "}
                to your profile to see what students like you eat.{" "}
                <Link href="/profile/setup" className="font-medium text-teal underline">
                  Edit profile
                </Link>
              </p>
            ) : null}
            {data.sections.map((s) => (
              <Section key={s.key} section={s} />
            ))}
            <ul className="space-y-1 text-xs text-muted-foreground">
              {data.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}

function Section({ section }: { section: CampusSection }) {
  const Icon = ICONS[section.key];
  const id = `campus-${section.key}`;
  return (
    <section aria-labelledby={id} className="space-y-3">
      <div>
        <h2 id={id} className="flex items-center gap-2 text-lg font-semibold">
          <Icon className="size-5 text-teal" aria-hidden="true" />
          {section.title}
        </h2>
        <p className="text-sm text-muted-foreground">{section.rule}</p>
      </div>
      {section.status === "ok" ? (
        <ul className="grid gap-3 md:grid-cols-2">
          {section.picks.map((p) => (
            <li key={p.item.place.slug}>
              <PickCard pick={p} anchor={section.anchor?.name ?? null} />
            </li>
          ))}
        </ul>
      ) : section.status === "empty" ? (
        <p className="rounded-(--radius-surface) border border-dashed p-4 text-sm text-muted-foreground">
          Nothing here yet within your budget and walking limit.
        </p>
      ) : null}
    </section>
  );
}

function PickCard({ pick, anchor }: { pick: CampusPick; anchor: string | null }) {
  const { place } = pick.item;
  const match = Math.round(pick.final_score * 100);
  return (
    <article className="surface flex h-full flex-col gap-3 p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2 font-semibold">
            <Link href={`/places/${place.slug}`} className="break-words hover:underline">
              {place.name}
            </Link>
            {place.synthetic_dataset ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
          </p>
          <p className="text-sm text-muted-foreground">
            {place.category.name}
            {place.area ? ` · ${place.area.name}` : ""}
            {place.rating
              ? ` · ${place.rating.overall_mean.toFixed(1)}/5 (${place.rating.review_count})`
              : ""}
          </p>
        </div>
        <div className="shrink-0 text-right">
          <p className="ticket text-xl tabular-nums" aria-label={`Match ${match} out of 100`}>
            {match}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">match</p>
        </div>
      </div>
      <p className="flex items-center gap-1.5 text-sm font-medium">
        <Users className="size-4 shrink-0 text-leaf" aria-hidden="true" />
        {pick.signal}
      </p>
      <p className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        {place.prices.min_bdt !== null ? (
          <PriceTicket amount={place.prices.min_bdt} label={`From Tk ${place.prices.min_bdt}`} />
        ) : null}
        {place.distance ? (
          <span className="inline-flex items-center gap-1 text-muted-foreground">
            <Footprints className="size-3.5" aria-hidden="true" />~
            {place.distance.estimated_walk_minutes} min
            {anchor ? ` from ${anchor}` : ""}, {formatDistance(place.distance.straight_line_m)}{" "}
            (estimate)
          </span>
        ) : null}
      </p>
    </article>
  );
}
