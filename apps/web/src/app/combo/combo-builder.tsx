"use client";

import { Check, Minus } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import { getCombos } from "@/services/meal-combos";
import type { ComboResponse, FoodGroup, MealCombo } from "@/types/api";

export const MIN_BUDGET = 40;
export const MAX_BUDGET = 150;
const STEP = 5;

export const GROUPS: { id: FoodGroup; label: string; hint: string }[] = [
  { id: "rice", label: "Rice", hint: "bhat, polao, khichuri" },
  { id: "protein", label: "Meat, fish or egg", hint: "chicken, beef, maach, dim" },
  { id: "vegetable", label: "Vegetables", hint: "sobji, bhaji, bhorta" },
  { id: "dal", label: "Dal", hint: "lentils" },
];
const GROUP_LABEL = Object.fromEntries(GROUPS.map((g) => [g.id, g.label])) as Record<
  FoodGroup,
  string
>;

const choice =
  "flex cursor-pointer items-start gap-3 rounded-(--radius-surface) border bg-card px-3 py-2.5 transition-colors hover:border-foreground/40 has-[:checked]:border-teal has-[:checked]:bg-teal/5 has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50";

function groupList(groups: FoodGroup[]): string {
  return groups.map((g) => GROUP_LABEL[g].toLowerCase()).join(" · ");
}

/** Wait until the slider settles before asking the API. */
function useSettled<T>(value: T, ms = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}

export function ComboBuilder({ initialBudget = 100 }: { initialBudget?: number }) {
  const [budget, setBudget] = useState(initialBudget);
  const [wanted, setWanted] = useState<FoodGroup[]>(GROUPS.map((g) => g.id));
  const [attempt, setAttempt] = useState(0);
  const query = useSettled(`${budget}|${wanted.join(",")}|${attempt}`);
  const [result, setResult] = useState<{ query: string; data: ComboResponse } | null>(null);
  const [error, setError] = useState<{ query: string; message: string } | null>(null);

  useEffect(() => {
    const [b, groups] = query.split("|");
    if (!groups) return;
    const ctrl = new AbortController();
    getCombos(Number(b), groups.split(",") as FoodGroup[], ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted && data) setResult({ query, data });
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError({
          query,
          message: e instanceof ApiError ? e.message : "Could not build a combo right now.",
        });
      });
    return () => ctrl.abort();
  }, [query]);

  function toggle(group: FoodGroup) {
    setWanted((list) =>
      list.includes(group)
        ? list.filter((g) => g !== group)
        : GROUPS.map((g) => g.id).filter((g) => g === group || list.includes(g)),
    );
  }

  const failed = error?.query === query ? error.message : null;
  const loading = wanted.length > 0 && !failed && result?.query !== query;
  const data = wanted.length > 0 ? result?.data : undefined;
  const [best, ...others] = data?.combos ?? [];

  return (
    <div className="grid gap-8 lg:grid-cols-[20rem_minmax(0,1fr)]">
      <form
        className="space-y-6 self-start rounded-(--radius-surface) border bg-card p-4 sm:p-6"
        onSubmit={(e) => e.preventDefault()}
      >
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <label htmlFor="combo-budget" className="text-sm font-semibold">
              Your budget
            </label>
            <PriceTicket amount={budget} className="text-lg" />
          </div>
          <input
            id="combo-budget"
            type="range"
            min={MIN_BUDGET}
            max={MAX_BUDGET}
            step={STEP}
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            aria-valuetext={`Tk ${budget}`}
            className="h-6 w-full cursor-pointer accent-teal"
          />
          <div className="flex justify-between text-xs text-muted-foreground" aria-hidden="true">
            <span>Tk {MIN_BUDGET}</span>
            <span>Tk {MAX_BUDGET}</span>
          </div>
        </div>

        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm font-semibold">I want</legend>
          {GROUPS.map((g) => (
            <label key={g.id} className={choice}>
              <input
                type="checkbox"
                checked={wanted.includes(g.id)}
                onChange={() => toggle(g.id)}
                className="mt-0.5 size-4 accent-teal"
              />
              <span>
                <span className="block font-medium">{g.label}</span>
                <span className="block text-sm text-muted-foreground">{g.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <p className="text-xs text-muted-foreground">
          The budget is a hard limit. Each place gets its cheapest combo that covers as many of your
          choices as possible; one place per combo, because you eat in one place.
        </p>
      </form>

      <section aria-labelledby="combo-result" aria-busy={loading} className="min-w-0 space-y-6">
        <h2 id="combo-result" className="sr-only">
          Suggested combos
        </h2>
        {wanted.length === 0 ? (
          <EmptyState title="Choose at least one food">
            Tick rice, meat/fish/egg, vegetables or dal to build a meal.
          </EmptyState>
        ) : failed ? (
          <ErrorState message={failed} onRetry={() => setAttempt((a) => a + 1)} />
        ) : !data ? (
          <Skeleton className="h-80 w-full rounded-lg" />
        ) : !best ? (
          <EmptyState
            title={`No combo within Tk ${data.budget_bdt}`}
            action={
              <Link href="/places" className="text-sm font-medium text-teal underline">
                Explore all places
              </Link>
            }
          >
            No published place has a priced item for what you chose at this budget. Try a higher
            budget or fewer foods.
          </EmptyState>
        ) : (
          <div className={cn("space-y-6 transition-opacity", loading && "opacity-60")}>
            <BestCombo combo={best} wanted={data.wanted} />
            {others.length > 0 ? (
              <div className="space-y-3">
                <h3 className="font-semibold">Other places within Tk {data.budget_bdt}</h3>
                <ul className="grid gap-3 sm:grid-cols-2">
                  {others.map((c) => (
                    <li key={c.place.id}>
                      <OtherCombo combo={c} />
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <p className="text-xs text-muted-foreground">
              Prices are the latest recorded menu prices and may have changed. Food groups are read
              from dish names. Protein is shown only when every item in the combo has recorded
              nutrition; it is never guessed.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}

function PlaceLine({ combo }: { combo: MealCombo }) {
  const { place } = combo;
  return (
    <div className="min-w-0">
      <p className="flex flex-wrap items-center gap-2 font-semibold">
        <Link href={`/places/${place.slug}`} className="hover:underline">
          {place.name}
        </Link>
        {place.synthetic_dataset ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
      </p>
      <p className="text-sm text-muted-foreground">
        {place.category_name}
        {place.area_name ? ` · ${place.area_name}` : ""}
        {place.rating_average !== null
          ? ` · ${place.rating_average.toFixed(1)}/5 from ${place.rating_count} review${place.rating_count === 1 ? "" : "s"}`
          : " · no reviews yet"}
      </p>
    </div>
  );
}

function BestCombo({ combo, wanted }: { combo: MealCombo; wanted: FoodGroup[] }) {
  return (
    <article className="overflow-hidden rounded-(--radius-surface) border bg-card">
      <div className="space-y-1 border-b bg-teal/5 p-4 sm:p-5">
        <p className="text-sm font-semibold text-teal">Best combo</p>
        <PlaceLine combo={combo} />
      </div>
      <ul aria-label="Items in this combo" className="divide-y">
        {combo.items.map((item) => (
          <li key={item.id} className="flex items-center gap-3 px-4 py-3 sm:px-5">
            <span className="min-w-0 flex-1">
              <span className="block font-medium">{item.name}</span>
              <span className="block text-sm text-muted-foreground">{groupList(item.groups)}</span>
            </span>
            <PriceTicket amount={item.price_bdt} />
          </li>
        ))}
      </ul>
      <dl className="grid grid-cols-2 gap-px border-t bg-border">
        <div className="bg-card p-4 sm:p-5">
          <dt className="text-sm text-muted-foreground">Total cost</dt>
          <dd className="mt-1">
            <PriceTicket amount={combo.total_bdt} className="text-xl" />
          </dd>
        </div>
        <div className="bg-card p-4 sm:p-5">
          <dt className="text-sm text-muted-foreground">Money saved</dt>
          <dd className="mt-1">
            <PriceTicket amount={combo.saved_bdt} className="text-xl" />
          </dd>
        </div>
      </dl>
      {combo.protein_g != null ? (
        <p className="flex flex-wrap items-center gap-x-2 border-t px-4 py-3 text-sm sm:px-5">
          <span className="text-muted-foreground">
            {combo.protein_basis === "verified" ? "Protein" : "Est. protein"}
          </span>
          <span className="font-semibold tabular-nums">{combo.protein_g} g</span>
          <span className="text-xs text-muted-foreground">
            sum of the items&rsquo; recorded nutrition (
            {combo.protein_basis === "verified" ? "verified" : "estimate"})
          </span>
        </p>
      ) : null}
      <ul
        aria-label="Your choices"
        className="flex flex-wrap gap-x-4 gap-y-1 border-t p-4 text-sm sm:px-5"
      >
        {wanted.map((g) => {
          const ok = combo.covered.includes(g);
          const Icon = ok ? Check : Minus;
          return (
            <li key={g} className={cn("flex items-center gap-1", !ok && "text-muted-foreground")}>
              <Icon className={cn("size-4", ok && "text-leaf")} aria-hidden="true" />
              {GROUP_LABEL[g]}
              <span className="sr-only">{ok ? " included" : " not available within budget"}</span>
            </li>
          );
        })}
      </ul>
      {combo.missing.length > 0 ? (
        <p className="border-t px-4 py-3 text-sm sm:px-5">
          Not on the menu here, or over Tk {combo.saved_bdt + combo.total_bdt}:{" "}
          {groupList(combo.missing)}.
        </p>
      ) : null}
    </article>
  );
}

function OtherCombo({ combo }: { combo: MealCombo }) {
  return (
    <article className="flex h-full flex-col gap-3 rounded-(--radius-surface) border bg-card p-4">
      <PlaceLine combo={combo} />
      <p className="text-sm">{combo.items.map((i) => i.name).join(" + ")}</p>
      {combo.missing.length > 0 ? (
        <p className="text-sm text-muted-foreground">Without {groupList(combo.missing)}</p>
      ) : null}
      <p className="mt-auto flex items-center gap-2 text-sm">
        <PriceTicket amount={combo.total_bdt} label={`Total Tk ${combo.total_bdt}`} />
        <span className="text-muted-foreground">saves Tk {combo.saved_bdt}</span>
      </p>
    </article>
  );
}
