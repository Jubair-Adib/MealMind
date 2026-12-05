"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { MEAL_LABEL, formatDay } from "@/app/admin/canteen-demand/labels";
import { DevDataBadge } from "@/components/catalog/badges";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import { getPlanOptions, listMyPlans, savePlan, withdrawPlan } from "@/services/meal-plans";
import type { MealIntention, MealTime, PlanOptions } from "@/types/api";

const MEALS: MealTime[] = ["breakfast", "lunch", "snacks", "dinner"];

function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

function dayLabel(iso: string, today: string): string {
  if (iso === today) return "Today";
  if (iso === addDays(today, 1)) return "Tomorrow";
  return formatDay(iso).replace(/ \d{4}$/, "");
}

const choice =
  "flex cursor-pointer items-center gap-3 rounded-md border bg-card px-3 py-2.5 transition-colors hover:border-foreground/40 has-[:checked]:border-teal has-[:checked]:bg-teal/5 has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50 has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-50";

function Group({ legend, children }: { legend: string; children: ReactNode }) {
  return (
    <fieldset className="space-y-2">
      <legend className="mb-2 text-sm font-semibold">{legend}</legend>
      {children}
    </fieldset>
  );
}

export function MealPlanner() {
  const [options, setOptions] = useState<PlanOptions | null>(null);
  const [plans, setPlans] = useState<MealIntention[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [day, setDay] = useState("");
  const [placeId, setPlaceId] = useState("");
  const [meal, setMeal] = useState<MealTime>("lunch");
  const [itemId, setItemId] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    Promise.all([getPlanOptions(ctrl.signal), listMyPlans(ctrl.signal)])
      .then(([opts, mine]) => {
        setError(null);
        setOptions(opts);
        setPlans(mine);
        const tomorrow = addDays(opts.first_day, 1);
        const saved = mine.find((p) => p.service_date === tomorrow && p.meal_time === "lunch");
        setDay((d) => d || tomorrow);
        setPlaceId((p) => p || saved?.place_id || opts.places[0]?.id || "");
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError(e instanceof ApiError ? e.message : "Could not load the canteens.");
      });
    return () => ctrl.abort();
  }, [attempt]);

  const days = useMemo(() => {
    if (!options) return [];
    const out: string[] = [];
    for (let d = options.first_day; d <= options.last_day; d = addDays(d, 1)) out.push(d);
    return out;
  }, [options]);

  const place = options?.places.find((p) => p.id === placeId);
  const servedMeals = new Set(place?.items.flatMap((i) => i.meal_times) ?? []);
  // The chosen meal, or the canteen's first served meal if it does not serve that one.
  const activeMeal = servedMeals.has(meal) ? meal : (MEALS.find((m) => servedMeals.has(m)) ?? meal);
  const items = place?.items.filter((i) => i.meal_times.includes(activeMeal)) ?? [];
  const existing = plans.find((p) => p.service_date === day && p.meal_time === activeMeal);
  const plannedItem = existing?.place_id === placeId ? existing.menu_item_id : "";
  const activeItem = items.some((i) => i.id === itemId)
    ? itemId
    : plannedItem || (items[0]?.id ?? "");

  /** Move to another day or meal, showing the saved plan for it when there is one. */
  function choose(nextDay: string, nextMeal: MealTime) {
    const saved = plans.find((p) => p.service_date === nextDay && p.meal_time === nextMeal);
    setDay(nextDay);
    setMeal(nextMeal);
    if (saved) setPlaceId(saved.place_id);
    setItemId(saved?.menu_item_id ?? "");
  }

  if (error) return <ErrorState message={error} onRetry={() => setAttempt((a) => a + 1)} />;
  if (!options) return <Skeleton className="h-96 w-full rounded-md" />;
  if (options.places.length === 0) {
    return (
      <EmptyState
        title="No canteens to plan at yet"
        action={
          <Link href="/places" className={buttonVariants({ className: "h-10" })}>
            Explore places
          </Link>
        }
      >
        Canteens and hall dining rooms appear here once they have a published menu.
      </EmptyState>
    );
  }

  const today = options.first_day;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!place || !activeItem) return;
    setBusy(true);
    try {
      const saved = await savePlan(day, activeMeal, place.id, activeItem);
      setItemId(saved.menu_item_id);
      setPlans((list) =>
        [
          ...list.filter((p) => !(p.service_date === day && p.meal_time === activeMeal)),
          saved,
        ].sort(
          (a, b) =>
            a.service_date.localeCompare(b.service_date) ||
            MEALS.indexOf(a.meal_time) - MEALS.indexOf(b.meal_time),
        ),
      );
      setStatus(
        `Saved: ${MEAL_LABEL[activeMeal].toLowerCase()} ${dayLabel(day, today).toLowerCase()}, ${saved.item_name} at ${saved.place_name}.`,
      );
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not save your plan.");
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(plan: MealIntention) {
    try {
      await withdrawPlan(plan.service_date, plan.meal_time);
      setPlans((list) => list.filter((p) => p !== plan));
      setStatus(`Withdrew your ${MEAL_LABEL[plan.meal_time].toLowerCase()} plan.`);
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not withdraw the plan.");
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_18rem]">
      <form onSubmit={submit} className="space-y-6 rounded-lg border bg-card p-4 sm:p-6">
        <div className="space-y-2">
          <label htmlFor="plan-day" className="text-sm font-semibold">
            Day
          </label>
          <select
            id="plan-day"
            value={day}
            onChange={(e) => choose(e.target.value, activeMeal)}
            className="block h-10 w-full max-w-xs rounded-md border border-input bg-card px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/40"
          >
            {days.map((d) => (
              <option key={d} value={d}>
                {dayLabel(d, options.first_day)}
              </option>
            ))}
          </select>
        </div>

        <Group legend="Where do you want to eat?">
          {options.places.map((p) => (
            <label key={p.id} className={choice}>
              <input
                type="radio"
                name="place"
                value={p.id}
                checked={p.id === placeId}
                onChange={() => {
                  setPlaceId(p.id);
                  setItemId("");
                }}
                className="size-4 accent-teal"
              />
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2 font-medium">
                  {p.name}
                  {p.is_synthetic ? <DevDataBadge dataset={p.synthetic_dataset} /> : null}
                </span>
                <span className="block text-sm text-muted-foreground">
                  {p.category_name}
                  {p.area_name ? ` · ${p.area_name}` : ""}
                </span>
              </span>
            </label>
          ))}
        </Group>

        <Group legend="Meal time">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {MEALS.map((m) => (
              <label key={m} className={cn(choice, "justify-center")}>
                <input
                  type="radio"
                  name="meal"
                  value={m}
                  checked={m === activeMeal}
                  disabled={!servedMeals.has(m)}
                  onChange={() => choose(day, m)}
                  className="sr-only"
                />
                <span className="text-sm font-medium">{MEAL_LABEL[m]}</span>
              </label>
            ))}
          </div>
        </Group>

        <Group legend="Food choice">
          {items.map((item) => (
            <label key={item.id} className={choice}>
              <input
                type="radio"
                name="item"
                value={item.id}
                checked={item.id === activeItem}
                onChange={() => setItemId(item.id)}
                className="size-4 accent-teal"
              />
              <span className="min-w-0 flex-1 font-medium">{item.name}</span>
              <PriceTicket amount={item.price_bdt} muted={item.price_bdt === null} />
            </label>
          ))}
        </Group>

        <div className="space-y-3">
          <Button type="submit" className="h-11 w-full" disabled={busy || !activeItem}>
            {existing ? "Update my plan" : "Submit meal intention"}
          </Button>
          <p className="text-xs text-muted-foreground">
            Not an order: you can change or withdraw it any time, and you pay at the counter as
            usual. Canteens only see how many students planned each item, never who.
          </p>
          {status ? (
            <p role="status" className="text-sm">
              {status}
            </p>
          ) : null}
        </div>
      </form>

      <section aria-labelledby="my-plans" className="space-y-3">
        <h2 id="my-plans" className="font-display text-lg font-bold">
          Your upcoming plans
        </h2>
        {plans.length === 0 ? (
          <p className="text-sm text-muted-foreground">No plans yet.</p>
        ) : (
          <ul className="divide-y rounded-md border bg-card">
            {plans.map((p) => (
              <li key={`${p.service_date}-${p.meal_time}`} className="space-y-1 p-3 text-sm">
                <p className="font-medium">
                  {dayLabel(p.service_date, options.first_day)} · {MEAL_LABEL[p.meal_time]}
                </p>
                <p>
                  {p.item_name} at {p.place_name}
                </p>
                <button
                  type="button"
                  onClick={() => void withdraw(p)}
                  aria-label={`Withdraw ${MEAL_LABEL[p.meal_time].toLowerCase()} plan for ${dayLabel(p.service_date, options.first_day)}`}
                  className="text-sm font-medium text-teal underline-offset-4 hover:underline"
                >
                  Withdraw
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
