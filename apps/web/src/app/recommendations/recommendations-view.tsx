"use client";

import { Info, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { useLocation } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import { ImportanceSliders } from "@/components/recommendations/importance-sliders";
import { RankerStatus } from "@/components/recommendations/ranker-status";
import { RecommendationCard } from "@/components/recommendations/recommendation-card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { formatBdt } from "@/lib/catalog-format";
import { EXCLUSION_LABELS, FACTOR_LABELS, percent } from "@/lib/recommendation-format";
import { ApiError } from "@/services/api-client";
import { listAreas } from "@/services/catalog";
import {
  getConsent,
  getPreferences,
  getRecommendations,
  listModes,
  savePreferences,
  setConsent,
} from "@/services/recommendations";
import type {
  Area,
  FactorValues,
  Preferences,
  RecommendationMode,
  RecommendationModeKey,
  RecommendationResponse,
} from "@/types/api";

const WALK_LIMITS = [5, 10, 15, 20] as const;
const MODE_KEYS: RecommendationModeKey[] = [
  "best_overall",
  "cheapest_acceptable",
  "best_value",
  "closest_acceptable",
  "best_quality_within_budget",
  "hygiene_focused",
];

type Result =
  | { key: string; kind: "ready"; data: RecommendationResponse }
  | { key: string; kind: "error"; message: string; code?: string };

export function RecommendationsView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const { status, me } = useAuth();
  const { origin } = useLocation();
  const signedIn = status === "authenticated" && me !== null;

  const modeParam = params.get("mode") as RecommendationModeKey | null;
  const mode: RecommendationModeKey =
    modeParam && MODE_KEYS.includes(modeParam) ? modeParam : "best_overall";
  const budgetParam = Number(params.get("budget"));
  const budget = Number.isInteger(budgetParam) && budgetParam >= 10 ? budgetParam : undefined;
  const walkParam = Number(params.get("walk"));
  const walk = (WALK_LIMITS as readonly number[]).includes(walkParam) ? walkParam : undefined;
  const veg = params.get("veg") === "1" ? true : undefined;
  const preferWeighted = params.get("ranker") === "weighted";

  const [modes, setModes] = useState<RecommendationMode[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [importance, setImportance] = useState<FactorValues | null>(null);
  const [applied, setApplied] = useState<FactorValues | null>(null);
  const [adjustOpen, setAdjustOpen] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [consent, setConsentState] = useState<boolean | null>(null);
  const [draftBudget, setDraftBudget] = useState(budget ? String(budget) : "");
  const [result, setResult] = useState<Result | null>(null);
  const [contextOpen, setContextOpen] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    listModes()
      .then(setModes)
      .catch(() => undefined);
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!signedIn) return;
    let cancelled = false;
    getPreferences()
      .then((p) => {
        if (cancelled) return;
        setPrefs(p);
        setImportance(p.importance);
      })
      .catch(() => undefined);
    getConsent()
      .then((c) => !cancelled && setConsentState(c.granted))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [signedIn]);

  const originKey = origin
    ? origin.kind === "area"
      ? `area:${origin.areaSlug}`
      : `${origin.latitude.toFixed(4)},${origin.longitude.toFixed(4)}`
    : "none";
  const key = `${params.toString()}#${originKey}#${applied ? Object.values(applied).join("") : "saved"}#${status}#${version}`;

  useEffect(() => {
    if (status === "loading") return;
    const controller = new AbortController();
    getRecommendations(
      {
        mode,
        origin,
        budget,
        maxWalkMinutes: walk,
        vegetarianOnly: veg,
        importance: applied,
        limit: 10,
        ranker: preferWeighted ? "weighted" : "auto",
      },
      controller.signal,
    )
      .then((data) => setResult({ key, kind: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setResult({
          key,
          kind: "error",
          message: error instanceof ApiError ? error.message : "Could not load recommendations.",
          code: error instanceof ApiError ? error.code : undefined,
        });
      });
    return () => controller.abort();
    // `key` encodes every input.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  function update(changes: Record<string, string | undefined>) {
    const next = new URLSearchParams(params);
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }

  const current = result && result.key === key ? result : null;
  const selectedMode = modes.find((m) => m.key === mode);
  const data = current?.kind === "ready" ? current.data : null;
  const shownImportance = importance ?? prefs?.importance ?? null;
  const excluded = useMemo(
    () => Object.entries(data?.excluded ?? {}).filter(([, n]) => n > 0),
    [data],
  );

  async function saveAsPreferences() {
    if (!shownImportance) return;
    setSaveMessage(null);
    try {
      const saved = await savePreferences({ importance: shownImportance });
      setPrefs(saved);
      setApplied(null);
      setSaveMessage("Saved as your preferences.");
    } catch (e) {
      setSaveMessage(e instanceof ApiError ? e.message : "Could not save.");
    }
  }

  return (
    <div className="space-y-6">
      <section aria-labelledby="mode-heading" className="space-y-3">
        <h2 id="mode-heading" className="text-sm font-medium">
          What are you looking for?
        </h2>
        <div
          role="radiogroup"
          aria-labelledby="mode-heading"
          className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0"
        >
          {(modes.length
            ? modes
            : MODE_KEYS.map((k) => ({ key: k, label: k }) as RecommendationMode)
          ).map((m) => (
            <button
              key={m.key}
              type="button"
              role="radio"
              aria-checked={m.key === mode}
              onClick={() => update({ mode: m.key === "best_overall" ? undefined : m.key })}
              className={`h-10 shrink-0 rounded-md border px-4 text-sm font-medium whitespace-nowrap transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ${m.key === mode ? "border-primary bg-primary text-primary-foreground" : "border-input bg-card hover:border-primary"}`}
            >
              {m.label}
            </button>
          ))}
        </div>
        {selectedMode ? (
          <p className="text-sm text-muted-foreground">
            {selectedMode.description}{" "}
            <span className="text-xs">
              <span className="font-medium">Rule:</span> {selectedMode.rule}
            </span>
            {selectedMode.survey_share ? (
              <span className="mt-1 block text-xs">
                {Math.round(selectedMode.survey_share * 100)}% of surveyed DU students (n = 51) put
                this first when their budget is limited.{" "}
                <Link href="/about/survey#priorities" className="underline underline-offset-2">
                  About the survey
                </Link>
              </span>
            ) : null}
          </p>
        ) : null}
      </section>

      <div className="grid gap-6 lg:grid-cols-[21rem_minmax(0,1fr)] lg:items-start lg:gap-8">
        <div className="space-y-4 lg:sticky lg:top-[calc(var(--header-h)+1rem)]">
          <Button
            type="button"
            variant="outline"
            className="h-auto min-h-11 w-full justify-between py-2 text-left whitespace-normal sm:hidden"
            aria-expanded={contextOpen}
            aria-controls="rec-situation"
            onClick={() => setContextOpen((o) => !o)}
          >
            <span className="min-w-0 text-sm">
              <span className="block font-medium break-words">
                {origin ? `From ${origin.label}` : "No starting point"} ·{" "}
                {formatBdt(data?.context.budget_bdt ?? budget ?? prefs?.max_budget_bdt ?? 80)}
                {walk ? ` · ≤ ${walk} min` : ""}
              </span>
              <span className="text-xs text-muted-foreground">
                {contextOpen ? "Hide" : "Change location, budget or walking limit"}
              </span>
            </span>
            <SlidersHorizontal className="size-4 shrink-0" aria-hidden="true" />
          </Button>
          <section
            id="rec-situation"
            aria-label="Your situation"
            className={`${contextOpen ? "grid" : "hidden"} gap-4 rounded-md border bg-card p-4 sm:grid md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:grid-cols-1`}
          >
            <LocationSelector areas={areas} idPrefix="rec" />
            <div className="space-y-4">
              <form
                className="space-y-1.5"
                onSubmit={(e) => {
                  e.preventDefault();
                  const n = Number(draftBudget);
                  update({ budget: Number.isInteger(n) && n >= 10 ? String(n) : undefined });
                }}
              >
                <Label htmlFor="rec-budget">Budget per item (Tk)</Label>
                <div className="flex gap-2">
                  <Input
                    id="rec-budget"
                    inputMode="numeric"
                    value={draftBudget}
                    placeholder={String(data?.context.budget_bdt ?? prefs?.max_budget_bdt ?? 80)}
                    onChange={(e) => setDraftBudget(e.target.value.replace(/\D/g, "").slice(0, 4))}
                    className="h-10"
                  />
                  <Button type="submit" variant="outline" className="h-10">
                    Apply
                  </Button>
                </div>
              </form>
              <fieldset className="space-y-1.5">
                <legend className="text-sm font-medium">Walking limit</legend>
                <div className="flex flex-wrap gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant={!walk ? "default" : "outline"}
                    aria-pressed={!walk}
                    onClick={() => update({ walk: undefined })}
                  >
                    No limit
                  </Button>
                  {WALK_LIMITS.map((m) => (
                    <Button
                      key={m}
                      type="button"
                      size="sm"
                      variant={walk === m ? "default" : "outline"}
                      aria-pressed={walk === m}
                      onClick={() => update({ walk: String(m) })}
                    >
                      ≤ {m} min
                    </Button>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  A limit removes farther places (estimated walk, needs a starting point). Without
                  one, distance only affects the order.
                </p>
              </fieldset>
              <label className="flex min-h-10 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={veg === true}
                  onChange={(e) => update({ veg: e.target.checked ? "1" : undefined })}
                />
                Vegetarian options only
              </label>
            </div>
          </section>

          <section aria-labelledby="adjust-heading" className="rounded-md border bg-card">
            <button
              type="button"
              className="flex w-full items-center justify-between gap-2 p-4 text-left focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
              aria-expanded={adjustOpen}
              aria-controls="adjust-panel"
              onClick={() => setAdjustOpen((o) => !o)}
            >
              <span id="adjust-heading" className="flex items-center gap-2 font-medium">
                <SlidersHorizontal className="size-4" aria-hidden="true" /> Adjust what matters
              </span>
              <span className="text-xs text-muted-foreground">
                {applied
                  ? "Custom for this view"
                  : data?.context.weights_source === "custom"
                    ? "Your saved preferences"
                    : "Typical student defaults"}
              </span>
            </button>
            {adjustOpen ? (
              <div id="adjust-panel" className="space-y-4 border-t p-4">
                <ImportanceSliders
                  value={
                    shownImportance ?? {
                      price: 4,
                      distance: 4,
                      quality: 5,
                      hygiene: 4,
                      environment: 2,
                      rating: 2,
                    }
                  }
                  onChange={setImportance}
                  idPrefix="rec-imp"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    className="h-10"
                    disabled={
                      !shownImportance || Object.values(shownImportance).every((v) => v === 0)
                    }
                    onClick={() => shownImportance && setApplied({ ...shownImportance })}
                  >
                    Update results
                  </Button>
                  {signedIn ? (
                    <Button
                      type="button"
                      variant="outline"
                      className="h-10"
                      onClick={saveAsPreferences}
                      disabled={!shownImportance}
                    >
                      Save as my preferences
                    </Button>
                  ) : (
                    <span className="text-xs text-muted-foreground">
                      <Link
                        href="/login?next=/recommendations"
                        className="text-primary underline-offset-4 hover:underline"
                      >
                        Sign in
                      </Link>{" "}
                      to save these.
                    </span>
                  )}
                  {saveMessage ? (
                    <span role="status" className="text-sm text-muted-foreground">
                      {saveMessage}
                    </span>
                  ) : null}
                </div>
                <p className="text-xs text-muted-foreground">
                  {prefs?.cohort_default_note ??
                    "Defaults are cohort-level averages from the MealMind survey of 51 DU students; they are not anyone's personal answers."}{" "}
                  <Link href="/about/survey" className="underline underline-offset-2">
                    Survey results
                  </Link>
                </p>
              </div>
            ) : null}
          </section>
        </div>
        <div className="min-w-0 space-y-6">
          <section aria-labelledby="results-heading" aria-busy={!current} className="space-y-3">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <h2 id="results-heading" className="text-2xl font-bold">
                {selectedMode?.label ?? "Recommendations"}
              </h2>
              {data ? (
                <p className="text-sm text-muted-foreground" role="status">
                  {data.eligible} of {data.candidates} places fit · budget{" "}
                  {formatBdt(data.context.budget_bdt)}
                  {data.context.strict_walk_limit
                    ? ` · ≤ ${data.context.max_walk_minutes} min walk`
                    : ""}
                </p>
              ) : null}
            </div>
            <RankerStatus
              ranker={data?.ranker ?? null}
              mode={mode}
              preferWeighted={preferWeighted}
              onChange={(weighted) => update({ ranker: weighted ? "weighted" : undefined })}
            />
            {data ? <WeightsLine data={data} /> : null}
            {!current ? (
              <div className="space-y-3">
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-36 w-full rounded-xl" />
                ))}
              </div>
            ) : current.kind === "error" ? (
              current.code === "location_required" ? (
                <EmptyState title="Choose a starting point">
                  This mode ranks by distance. Use your location, pick a point on the map or choose
                  an area above.
                </EmptyState>
              ) : (
                <ErrorState message={current.message} onRetry={() => setVersion((v) => v + 1)} />
              )
            ) : current.data.items.length === 0 ? (
              <EmptyState
                title="No places fit these limits"
                action={
                  <Link
                    href={pathname}
                    className={buttonVariants({ variant: "outline", className: "h-10" })}
                  >
                    Reset limits
                  </Link>
                }
              >
                {excluded.length
                  ? `Left out: ${excluded.map(([r, n]) => `${n} ${EXCLUSION_LABELS[r] ?? r}`).join(", ")}. Try a higher budget or a longer walk.`
                  : "There are no published places yet."}
              </EmptyState>
            ) : (
              <>
                {current.data.insufficient_evidence ? (
                  <p className="flex items-start gap-2 rounded-md bg-accent p-3 text-sm text-accent-foreground">
                    <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                    These places have few or no student ratings yet, so their quality and hygiene
                    scores use typical values. Treat the order as a rough guide.
                  </p>
                ) : null}
                <ol
                  className="divide-y overflow-hidden rounded-md border [&>li:first-child]:mb-4 [&>li:first-child]:border-0"
                  aria-label="Ranked recommendations"
                >
                  {current.data.items.map((item, i) => (
                    <li key={item.place.slug} className={i === 0 ? "-m-px bg-canvas" : undefined}>
                      <RecommendationCard
                        item={item}
                        runId={current.data.run_id}
                        featured={i === 0}
                      />
                    </li>
                  ))}
                </ol>
                {excluded.length ? (
                  <p className="text-xs text-muted-foreground">
                    Not shown:{" "}
                    {excluded.map(([r, n]) => `${n} ${EXCLUSION_LABELS[r] ?? r}`).join(" · ")}.
                  </p>
                ) : null}
                <ul className="space-y-1 text-xs text-muted-foreground">
                  {current.data.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </>
            )}
          </section>

          {signedIn && consent !== null ? (
            <section
              aria-labelledby="consent-heading"
              className="rounded-md border bg-card p-4 text-sm"
            >
              <h2 id="consent-heading" className="font-medium">
                Recommendation history
              </h2>
              <label className="mt-2 flex items-start gap-2">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 accent-primary"
                  checked={consent}
                  onChange={async (e) => {
                    const next = await setConsent(e.target.checked).catch(() => null);
                    if (next) {
                      setConsentState(next.granted);
                      setVersion((v) => v + 1);
                    }
                  }}
                />
                <span>
                  Save my recommendations and feedback to help evaluate MealMind. Your precise
                  location is never stored. You can turn this off at any time.
                </span>
              </label>
              {consent ? null : (
                <p className="mt-1 text-xs text-muted-foreground">
                  Turn this on to rate recommendations.
                </p>
              )}
            </section>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function WeightsLine({ data }: { data: RecommendationResponse }) {
  const parts = Object.entries(data.context.effective_weights)
    .filter(([, w]) => w > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([k, w]) => `${FACTOR_LABELS[k as keyof typeof FACTOR_LABELS] ?? k} ${percent(w)}`);
  return (
    <p className="text-xs text-muted-foreground">
      {data.ranker?.kind === "ml" ? "Your preference weights (model input): " : "Score weights: "}
      {parts.join(" · ")}
      {data.context.origin.source === "none" ? " · distance not used (no starting point)" : ""}
    </p>
  );
}
