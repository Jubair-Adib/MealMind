"use client";

import { Database, Footprints, Info, Search, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { DevDataBadge, RatingChip } from "@/components/catalog/badges";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { useLocation } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import { RecommendationCard } from "@/components/recommendations/recommendation-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDate } from "@/lib/catalog-format";
import { walkLabel } from "@/lib/location";
import { ApiError } from "@/services/api-client";
import { askAssistant } from "@/services/assistant";
import { listAreas } from "@/services/catalog";
import type { Area, AssistantResponse, DistanceInfo } from "@/types/api";

export const EXAMPLES = [
  "TSC er ashepashe ৮০ takar moddhe bhalo khabar dekhao",
  "Ami CSE department-e achhi, ৫ minuter moddhe kothay khete pari?",
  "১০০ takar moddhe beshi protein kothay pabo?",
  "Ajke khichuri kothay pawa jabe?",
] as const;

const FIELD_LABELS: Record<string, string> = {
  budget_bdt: "Budget",
  max_walk_minutes: "Walk",
  area: "Start",
  department: "Department",
  dish: "Dish",
  health: "Health",
  vegetarian: "Diet",
  priority: "Priority",
};

const ORIGIN_REASONS: Record<AssistantResponse["interpretation"]["origin_reason"], string> = {
  question: "from your question",
  department: "your department's building",
  chosen: "the start you chose",
  saved: "your saved area",
  none: "",
};

function Distance({ distance }: { distance: DistanceInfo | null }) {
  if (!distance) return null;
  return (
    <span className="inline-flex items-center gap-1">
      <Footprints className="size-3.5" aria-hidden="true" />
      {walkLabel(distance)} <span className="text-muted-foreground">(estimate)</span>
    </span>
  );
}

function Understood({ data }: { data: AssistantResponse }) {
  const { interpretation: info, parser } = data;
  const origin = info.origin.area?.name;
  return (
    <section aria-labelledby="understood-heading" className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="understood-heading" className="font-semibold">
          What I understood
        </h2>
        <span className="text-xs text-muted-foreground">
          {parser.kind === "llm"
            ? `Filters read by ${parser.model ?? "Claude"} via Anthropic's API (it never supplies results)`
            : "Filters read by MealMind's built-in rules"}
        </span>
      </div>
      {info.chips.length ? (
        <ul className="flex flex-wrap gap-2" aria-label="Filters from your question">
          {info.chips.map((c, i) => (
            <li key={`${c.field}-${i}`}>
              <Badge
                variant="outline"
                className="h-auto gap-1 py-1 text-sm"
                title={c.matched_text ? `From “${c.matched_text}”` : undefined}
              >
                <span className="text-muted-foreground">{FIELD_LABELS[c.field] ?? c.field}:</span>
                {c.value}
              </Badge>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">No filters recognised.</p>
      )}
      {origin ? (
        <p className="text-sm">
          Distances from <span className="font-medium">{origin}</span>
          {info.origin_reason !== "question" ? ` (${ORIGIN_REASONS[info.origin_reason]})` : ""}.
        </p>
      ) : null}
      {data.notes.length ? (
        <ul className="space-y-1.5" aria-label="Notes">
          {data.notes.map((n) => (
            <li key={n} className="flex items-start gap-2 text-sm text-muted-foreground">
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              {n}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

function Results({ data }: { data: AssistantResponse }) {
  if (data.intent === "places" && data.recommendations) {
    const recs = data.recommendations;
    if (!recs.items.length) return <NoMatch />;
    return (
      <ol
        className="divide-y overflow-hidden rounded-md border [&>li:first-child]:mb-4 [&>li:first-child]:border-0"
        aria-label="Ranked places"
      >
        {recs.items.map((item, i) => (
          <li key={item.place.slug} className={i === 0 ? "-m-px bg-canvas" : undefined}>
            <RecommendationCard item={item} runId={recs.run_id} featured={i === 0} />
          </li>
        ))}
      </ol>
    );
  }
  if (data.intent === "dish") {
    if (!data.dishes.length) return <NoMatch dish={data.interpretation.dish} />;
    return (
      <ul className="divide-y rounded-md border" aria-label="Where to find it">
        {data.dishes.map((d) => (
          <li key={d.id} className="flex flex-wrap items-start justify-between gap-3 p-4">
            <div className="min-w-0 space-y-1">
              <p className="font-medium">{d.name}</p>
              <p className="text-sm">
                <Link href={`/places/${d.place.slug}`} className="font-medium text-teal underline">
                  {d.place.name}
                </Link>
                <span className="text-muted-foreground">
                  {" "}
                  · {d.place.category_name}
                  {d.place.area_name ? ` · ${d.place.area_name}` : ""}
                </span>
              </p>
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                <RatingChip rating={d.place.rating} />
                <Distance distance={d.distance} />
                {d.place.synthetic_dataset ? (
                  <DevDataBadge dataset={d.place.synthetic_dataset} />
                ) : null}
              </p>
            </div>
            <div className="text-right">
              <PriceTicket amount={d.price_bdt} />
              {d.price_checked_at ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Checked {formatDate(d.price_checked_at)}
                </p>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    );
  }
  if (!data.healthy.length) return <NoMatch healthy />;
  return (
    <ul className="divide-y rounded-md border" aria-label="Matching dishes">
      {data.healthy.map(({ item, distance }) => (
        <li key={item.id} className="flex flex-wrap items-start justify-between gap-3 p-4">
          <div className="min-w-0 space-y-1">
            <p className="font-medium">{item.name}</p>
            <p className="text-sm">
              <Link href={`/places/${item.place.slug}`} className="font-medium text-teal underline">
                {item.place.name}
              </Link>
              {item.place.area_name ? (
                <span className="text-muted-foreground"> · {item.place.area_name}</span>
              ) : null}
            </p>
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span>
                <span className="font-medium tabular-nums">{item.nutrition.protein_g} g</span>{" "}
                protein · {item.nutrition.calories_kcal} kcal
                <span className="text-muted-foreground">
                  {" "}
                  ({item.nutrition.basis === "verified" ? "verified" : "estimate"})
                </span>
              </span>
              <Distance distance={distance} />
              {item.place.synthetic_dataset ? (
                <DevDataBadge dataset={item.place.synthetic_dataset} />
              ) : null}
            </p>
          </div>
          <PriceTicket amount={item.price_bdt} />
        </li>
      ))}
    </ul>
  );
}

function NoMatch({ dish, healthy = false }: { dish?: string | null; healthy?: boolean }) {
  return (
    <EmptyState title="Nothing in MealMind matches yet">
      {dish
        ? `No open place lists “${dish}” within these limits. Try a higher budget, a longer walk or another dish.`
        : healthy
          ? "No dish with recorded nutrition matches these limits. Nutrition is only shown where it has been recorded."
          : "No place passes these limits. Try a higher budget or a longer walk."}
    </EmptyState>
  );
}

export function FoodAssistant() {
  const { origin } = useLocation();
  const [areas, setAreas] = useState<Area[]>([]);
  const [text, setText] = useState("");
  const [asked, setAsked] = useState<{ query: string; n: number } | null>(null);
  const [result, setResult] = useState<{ n: number; data: AssistantResponse } | null>(null);
  const [error, setError] = useState<{ n: number; message: string } | null>(null);
  const counter = useRef(0);

  useEffect(() => {
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!asked) return;
    const ctrl = new AbortController();
    askAssistant(asked.query, origin, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted && data) setResult({ n: asked.n, data });
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError({
          n: asked.n,
          message: e instanceof ApiError ? e.message : "Could not answer right now.",
        });
      });
    return () => ctrl.abort();
    // Re-ask when the chosen start changes; `asked.n` changes on every submit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked, origin?.areaSlug, origin?.latitude, origin?.longitude]);

  function ask(query: string) {
    const q = query.trim();
    if (q.length < 2) return;
    setText(q);
    counter.current += 1;
    setAsked({ query: q, n: counter.current });
  }

  const loading = asked !== null && result?.n !== asked.n && error?.n !== asked.n;
  const failed = asked && error?.n === asked.n ? error.message : null;
  const data = result?.data ?? null;

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_18rem]">
      <div className="min-w-0 space-y-6">
        <form
          role="search"
          aria-label="Ask MealMind"
          className="space-y-3 rounded-lg border bg-card p-4 sm:p-5"
          onSubmit={(e) => {
            e.preventDefault();
            ask(text);
          }}
        >
          <Label htmlFor="assistant-query" className="text-sm font-semibold">
            Your question
          </Label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              id="assistant-query"
              value={text}
              maxLength={300}
              autoComplete="off"
              placeholder="e.g. Nilkhet e 60 takar moddhe cha"
              onChange={(e) => setText(e.target.value)}
              className="h-11 text-base"
            />
            <Button type="submit" className="h-11 shrink-0" disabled={text.trim().length < 2}>
              <Search className="size-4" aria-hidden="true" />
              Ask
            </Button>
          </div>
          <div className="space-y-2">
            <p className="text-xs text-muted-foreground">Try one of these:</p>
            <ul className="flex flex-wrap gap-2">
              {EXAMPLES.map((ex) => (
                <li key={ex}>
                  <button
                    type="button"
                    onClick={() => ask(ex)}
                    className="rounded-md border bg-background px-2.5 py-1.5 text-left text-sm transition-colors hover:border-foreground/40 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                  >
                    {ex}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </form>

        <section aria-labelledby="answer-heading" aria-busy={loading} className="space-y-4">
          <h2 id="answer-heading" className="sr-only">
            Answer
          </h2>
          {!asked ? (
            <div className="flex items-start gap-3 rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
              <Sparkles className="mt-0.5 size-5 shrink-0 text-teal" aria-hidden="true" />
              <p>
                Mention a budget (৮০ টাকা, Tk 80), a place (TSC, Nilkhet, your hall or department),
                a walking time (৫ মিনিট), a dish (khichuri, cha) or a preference (protein, healthy,
                niramish, sasta, porishkar).
              </p>
            </div>
          ) : failed ? (
            <ErrorState message={failed} onRetry={() => ask(asked.query)} />
          ) : loading && !data ? (
            <Skeleton className="h-72 w-full rounded-lg" />
          ) : data ? (
            <div className={loading ? "space-y-4 opacity-60 transition-opacity" : "space-y-4"}>
              <Understood data={data} />
              <p className="text-sm font-medium" role="status">
                {data.total === 0
                  ? "No matches."
                  : `${data.total} ${data.total === 1 ? "match" : "matches"}${
                      data.intent === "places" &&
                      data.total > (data.recommendations?.items.length ?? 0)
                        ? `, top ${data.recommendations?.items.length ?? 0} shown`
                        : ""
                    }.`}
              </p>
              <Results data={data} />
            </div>
          ) : null}
        </section>
      </div>

      <aside className="space-y-4 self-start" aria-label="Start point and how answers work">
        <div className="space-y-2 rounded-lg border bg-card p-4">
          <p className="text-sm font-semibold">Start point</p>
          <p className="text-xs text-muted-foreground">
            Used when your question names no place. Optional.
          </p>
          <LocationSelector areas={areas} idPrefix="assistant" />
        </div>
        <div className="space-y-2 rounded-lg border p-4 text-sm">
          <p className="flex items-center gap-2 font-semibold">
            <Database className="size-4 text-teal" aria-hidden="true" />
            Answers come from MealMind
          </p>
          <p className="text-muted-foreground">
            The assistant only turns your question into filters. Places, dishes, prices and ratings
            are looked up in MealMind&rsquo;s listings; nothing is made up. Walking times are
            straight-line estimates. Your question is not saved.
          </p>
        </div>
      </aside>
    </div>
  );
}
