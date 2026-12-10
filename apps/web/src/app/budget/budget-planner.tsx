"use client";

import { Coffee, Moon, Soup, Sun, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { ErrorState } from "@/components/catalog/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { MEALS, setShare } from "@/lib/meal-shares";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import {
  deleteBudgetPlan,
  getBudgetOptions,
  getBudgetPlan,
  saveBudgetPlan,
} from "@/services/budget-planner";
import type { BudgetMeal, BudgetOptions, BudgetPlanInput, MealOptions } from "@/types/api";

export const DAY_CHOICES = [1, 5, 7, 10] as const;
export const PER_DAY_MIN = 20;
export const PER_DAY_MAX = 500;
const EXAMPLE: BudgetPlanInput = {
  total_bdt: 1400,
  days: 7,
  shares: { breakfast: 25, lunch: 40, snacks: 10, dinner: 25 },
};
const MEAL_INFO: Record<BudgetMeal, { label: string; icon: LucideIcon }> = {
  breakfast: { label: "Breakfast", icon: Sun },
  lunch: { label: "Lunch", icon: Soup },
  snacks: { label: "Evening snacks", icon: Coffee },
  dinner: { label: "Dinner", icon: Moon },
};

function useSettled<T>(value: T, ms = 250): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}

const same = (a: BudgetPlanInput, b: BudgetPlanInput) => JSON.stringify(a) === JSON.stringify(b);

export function BudgetPlanner() {
  const { status, me } = useAuth();
  const signedIn = status === "authenticated" && me !== null;
  const [input, setInput] = useState<BudgetPlanInput>(EXAMPLE);
  const [saved, setSaved] = useState<BudgetPlanInput | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([useSettled(input), attempt]);
  const [result, setResult] = useState<{ key: string; data: BudgetOptions } | null>(null);
  const [error, setError] = useState<{ key: string; message: string } | null>(null);

  // Signed-in students start from their saved plan.
  useEffect(() => {
    if (!signedIn) return;
    const ctrl = new AbortController();
    getBudgetPlan(ctrl.signal)
      .then((p) => {
        if (ctrl.signal.aborted || !p || !p.saved) return;
        const loaded = { total_bdt: p.total_bdt, days: p.days, shares: p.shares };
        setSaved(loaded);
        setInput(loaded);
      })
      .catch(() => undefined);
    return () => ctrl.abort();
  }, [signedIn]);

  useEffect(() => {
    const [q] = JSON.parse(key) as [BudgetPlanInput];
    const ctrl = new AbortController();
    getBudgetOptions(q, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted && data) setResult({ key, data });
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError({ key, message: e instanceof ApiError ? e.message : "Could not plan right now." });
      });
    return () => ctrl.abort();
  }, [key]);

  const min = PER_DAY_MIN * input.days;
  const max = PER_DAY_MAX * input.days;
  const step = input.days === 1 ? 5 : 10;
  const data = result?.data ?? null;
  const stale = result?.key !== key;
  const failed = error?.key === key ? error.message : null;
  const amounts = Object.fromEntries((data?.plan.meals ?? []).map((m) => [m.meal, m.amount_bdt]));

  function chooseDays(days: number) {
    setInput((i) => ({
      ...i,
      days,
      total_bdt: Math.min(PER_DAY_MAX * days, Math.max(PER_DAY_MIN * days, i.total_bdt)),
    }));
  }

  async function save() {
    setBusy(true);
    setMessage(null);
    try {
      const p = await saveBudgetPlan(input);
      setSaved({ total_bdt: p.total_bdt, days: p.days, shares: p.shares });
      setMessage({ ok: true, text: "Plan saved." });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Could not save." });
    } finally {
      setBusy(false);
    }
  }

  async function forget() {
    setBusy(true);
    setMessage(null);
    try {
      await deleteBudgetPlan();
      setSaved(null);
      setInput(EXAMPLE);
      setMessage({ ok: true, text: "Saved plan removed." });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Could not remove." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
      <form
        aria-label="Student meal budget planner"
        className="space-y-6 self-start rounded-(--radius-surface) border bg-card p-4 sm:p-6"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <label htmlFor="budget-total" className="text-sm font-semibold">
              Total food budget
            </label>
            <PriceTicket amount={input.total_bdt} className="text-lg" />
          </div>
          <input
            id="budget-total"
            type="range"
            min={min}
            max={max}
            step={step}
            value={input.total_bdt}
            onChange={(e) => setInput((i) => ({ ...i, total_bdt: Number(e.target.value) }))}
            aria-valuetext={`Tk ${input.total_bdt}`}
            className="h-6 w-full cursor-pointer accent-teal"
          />
          <div className="flex justify-between text-xs text-muted-foreground" aria-hidden="true">
            <span>Tk {min}</span>
            <span>Tk {max}</span>
          </div>
        </div>

        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm font-semibold">Number of days</legend>
          <div className="flex flex-wrap gap-2">
            {DAY_CHOICES.map((d) => (
              <label
                key={d}
                className="cursor-pointer rounded-(--radius-surface) border bg-card px-3 py-2 text-sm font-medium transition-colors hover:border-foreground/40 has-[:checked]:border-teal has-[:checked]:bg-teal/10 has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50"
              >
                <input
                  type="radio"
                  name="budget-days"
                  value={d}
                  checked={input.days === d}
                  onChange={() => chooseDays(d)}
                  className="sr-only"
                />
                {d === 1 ? "Just today" : `${d} days`}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="space-y-4 border-t pt-5">
          <div>
            <p className="text-sm text-muted-foreground">Available per day</p>
            {data ? (
              <PriceTicket
                amount={data.plan.per_day_bdt}
                className={cn("mt-1 text-3xl transition-opacity", stale && "opacity-60")}
              />
            ) : (
              <Skeleton className="mt-1 h-9 w-24" />
            )}
          </div>
          <ul className="space-y-4" aria-label="Per meal">
            {MEALS.map((meal) => {
              const { label, icon: Icon } = MEAL_INFO[meal];
              const pct = input.shares[meal];
              const id = `share-${meal}`;
              return (
                <li key={meal} className="space-y-1.5">
                  <div className="flex items-center justify-between gap-3">
                    <label htmlFor={id} className="flex items-center gap-2 font-medium">
                      <Icon className="size-4 text-teal" aria-hidden="true" />
                      {label}
                      <span className="text-sm font-normal text-muted-foreground tabular-nums">
                        {pct}%
                      </span>
                    </label>
                    {amounts[meal] !== undefined ? (
                      <PriceTicket
                        amount={amounts[meal]!}
                        className={cn("transition-opacity", stale && "opacity-60")}
                      />
                    ) : null}
                  </div>
                  <div className="relative h-2 rounded-full bg-muted" aria-hidden="true">
                    <div
                      className="absolute inset-y-0 left-0 rounded-full bg-teal"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <input
                    id={id}
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={pct}
                    onChange={(e) =>
                      setInput((i) => ({
                        ...i,
                        shares: setShare(i.shares, meal, Number(e.target.value)),
                      }))
                    }
                    aria-valuetext={`${pct} percent`}
                    className="h-5 w-full cursor-pointer accent-teal"
                  />
                </li>
              );
            })}
          </ul>
          <p className="text-xs text-muted-foreground">
            Example allocation (25 / 40 / 10 / 25 %), adjustable to how you eat. Moving one meal
            spreads the rest over the others; set a meal to 0 % to skip it. Amounts are whole taka.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t pt-4">
          {signedIn ? (
            <>
              <Button
                type="submit"
                className="h-10"
                disabled={busy || (saved !== null && same(saved, input))}
              >
                {saved && same(saved, input) ? "Saved" : "Save my plan"}
              </Button>
              {saved ? (
                <Button
                  type="button"
                  variant="ghost"
                  className="h-10"
                  disabled={busy}
                  onClick={forget}
                >
                  Forget saved plan
                </Button>
              ) : null}
            </>
          ) : (
            <p className="text-sm">
              <Link href="/login?next=%2Fbudget" className="font-medium text-teal underline">
                Sign in
              </Link>{" "}
              to save your plan.
            </p>
          )}
          {!same(input, EXAMPLE) ? (
            <Button
              type="button"
              variant="ghost"
              className="h-10"
              onClick={() => setInput(EXAMPLE)}
            >
              Reset to example
            </Button>
          ) : null}
          {message ? (
            <p
              role={message.ok ? "status" : "alert"}
              className={cn("w-full text-sm", message.ok ? "text-leaf" : "text-destructive")}
            >
              {message.text}
            </p>
          ) : null}
        </div>
      </form>

      <section aria-labelledby="buys-heading" aria-busy={stale} className="min-w-0 space-y-4">
        <h2 id="buys-heading" className="text-lg font-semibold">
          What each meal&rsquo;s budget buys
        </h2>
        {failed ? (
          <ErrorState message={failed} onRetry={() => setAttempt((a) => a + 1)} />
        ) : !data ? (
          <Skeleton className="h-80 w-full rounded-lg" />
        ) : (
          <>
            <ul
              className={cn("grid gap-3 transition-opacity sm:grid-cols-2", stale && "opacity-60")}
            >
              {data.meals.map((m) => (
                <li key={m.meal}>
                  <MealCard meal={m} categories={data.categories[m.meal]} />
                </li>
              ))}
            </ul>
            <p className="text-xs text-muted-foreground">
              Based on the latest recorded menu prices of published places, which may have changed.
              Each place shows the dearest item still within that meal&rsquo;s amount; places are
              ordered by their rating, adjusted for how many reviews it has.
            </p>
          </>
        )}
      </section>
    </div>
  );
}

function MealCard({ meal, categories }: { meal: MealOptions; categories: string[] }) {
  const { label, icon: Icon } = MEAL_INFO[meal.meal];
  return (
    <article className="flex h-full flex-col gap-3 rounded-(--radius-surface) border bg-card p-4">
      <div className="flex items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 font-semibold">
          <Icon className="size-4 text-teal" aria-hidden="true" />
          {label}
        </h3>
        <PriceTicket amount={meal.amount_bdt} />
      </div>
      {meal.amount_bdt === 0 ? (
        <p className="text-sm text-muted-foreground">Skipped in your plan.</p>
      ) : meal.options.length === 0 ? (
        <p className="text-sm">
          {meal.cheapest_bdt === null
            ? `No menu item is recorded for ${label.toLowerCase()} yet (${categories.join(", ") || "no category"}).`
            : `Nothing fits Tk ${meal.amount_bdt}: the cheapest ${label.toLowerCase()} item is Tk ${meal.cheapest_bdt}, Tk ${meal.shortfall_bdt} more. Move some budget here.`}
        </p>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">
            {meal.items_within} {meal.items_within === 1 ? "item" : "items"} at {meal.places_within}{" "}
            {meal.places_within === 1 ? "place" : "places"} within budget
          </p>
          <ul className="divide-y" aria-label={`${label} options`}>
            {meal.options.map((o) => (
              <li key={o.item_id} className="flex items-center gap-3 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium break-words">{o.item_name}</span>
                  <span className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
                    <Link href={`/places/${o.place.slug}`} className="break-words hover:underline">
                      {o.place.name}
                    </Link>
                    {o.place.rating_average !== null ? (
                      <span>
                        {o.place.rating_average.toFixed(1)}/5 ({o.place.rating_count})
                      </span>
                    ) : (
                      <span>no reviews yet</span>
                    )}
                    {o.place.synthetic_dataset ? (
                      <DevDataBadge dataset={o.place.synthetic_dataset} />
                    ) : null}
                  </span>
                </span>
                <PriceTicket amount={o.price_bdt} />
              </li>
            ))}
          </ul>
        </>
      )}
    </article>
  );
}
