"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { ErrorState } from "@/components/catalog/states";
import { ImportanceSliders } from "@/components/recommendations/importance-sliders";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/services/api-client";
import { listAreas } from "@/services/catalog";
import { getPreferences, savePreferences } from "@/services/recommendations";
import type { Area, FactorValues, Preferences } from "@/types/api";

const selectClass =
  "h-10 w-full rounded-lg border border-input bg-background px-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm";

export function PreferencesForm() {
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [areas, setAreas] = useState<Area[]>([]);
  const [importance, setImportance] = useState<FactorValues | null>(null);
  const [budget, setBudget] = useState("");
  const [flex, setFlex] = useState(20);
  const [walk, setWalk] = useState(15);
  const [area, setArea] = useState("");
  const [veg, setVeg] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  function apply(p: Preferences) {
    setPrefs(p);
    setImportance(p.importance);
    setBudget(String(p.max_budget_bdt));
    setFlex(p.budget_flexibility_pct);
    setWalk(p.max_walk_minutes);
    setArea(p.default_area_slug ?? "");
    setVeg(p.vegetarian_only);
  }

  useEffect(() => {
    getPreferences()
      .then(apply)
      .catch((e: unknown) =>
        setLoadError(e instanceof ApiError ? e.message : "Could not load preferences."),
      );
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>, reset = false) {
    event.preventDefault();
    if (!importance) return;
    const amount = Number(budget);
    if (!Number.isInteger(amount) || amount < 10 || amount > 5000) {
      setError("Budget must be a whole number of taka between 10 and 5000.");
      return;
    }
    setPending(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await savePreferences({
        ...(reset ? { reset_weights: true } : { importance }),
        max_budget_bdt: amount,
        budget_flexibility_pct: flex,
        max_walk_minutes: walk,
        vegetarian_only: veg,
        ...(area ? { default_area_slug: area } : { clear_default_area: true }),
      });
      apply(saved);
      setMessage(reset ? "Weights reset to the student defaults." : "Preferences saved.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save preferences.");
    } finally {
      setPending(false);
    }
  }

  if (loadError) return <ErrorState message={loadError} onRetry={() => window.location.reload()} />;
  if (!prefs || !importance) {
    return (
      <div className="space-y-3" aria-busy="true">
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }
  return (
    <form onSubmit={(e) => submit(e)} className="space-y-6" aria-label="Recommendation preferences">
      {message ? (
        <p role="status" className="rounded-md bg-accent p-3 text-sm text-accent-foreground">
          {message}{" "}
          <Link href="/recommendations" className="font-medium underline underline-offset-4">
            See recommendations
          </Link>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </p>
      ) : null}
      <fieldset className="space-y-3 rounded-xl border bg-card p-4">
        <legend className="px-1 font-medium">How much does each factor matter?</legend>
        <p className="text-xs text-muted-foreground">
          {prefs.weights_source === "custom"
            ? "Your own weights."
            : "Currently the student defaults."}{" "}
          {prefs.cohort_default_note}
        </p>
        <ImportanceSliders value={importance} onChange={setImportance} idPrefix="pref" />
      </fieldset>
      <fieldset className="grid gap-4 rounded-xl border bg-card p-4 sm:grid-cols-2">
        <legend className="px-1 font-medium">Limits</legend>
        <div className="space-y-1.5">
          <Label htmlFor="pref-budget">Usual budget per item (Tk)</Label>
          <Input
            id="pref-budget"
            inputMode="numeric"
            value={budget}
            onChange={(e) => setBudget(e.target.value.replace(/\D/g, "").slice(0, 4))}
            className="h-10"
          />
          <p className="text-xs text-muted-foreground">
            Places need at least one item at or under this.
          </p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="pref-flex">Budget flexibility: {flex}%</Label>
          <input
            id="pref-flex"
            type="range"
            min={0}
            max={50}
            step={5}
            value={flex}
            onChange={(e) => setFlex(Number(e.target.value))}
            className="h-10 w-full accent-primary"
          />
          <p className="text-xs text-muted-foreground">
            How far above budget a typical item may be and still score on price.
          </p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="pref-walk">Comfortable walk (minutes)</Label>
          <select
            id="pref-walk"
            className={selectClass}
            value={walk}
            onChange={(e) => setWalk(Number(e.target.value))}
          >
            {[5, 10, 15, 20, 30].map((m) => (
              <option key={m} value={m}>
                {m} minutes
              </option>
            ))}
          </select>
          <p className="text-xs text-muted-foreground">
            A place this far scores half on distance (estimate).
          </p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="pref-area">Usual starting point</Label>
          <select
            id="pref-area"
            className={selectClass}
            value={area}
            onChange={(e) => setArea(e.target.value)}
          >
            <option value="">None — I&apos;ll choose each time</option>
            {areas
              .filter((a) => a.has_coordinates)
              .map((a) => (
                <option key={a.slug} value={a.slug}>
                  {a.is_synthetic ? `${a.name} (DEV data)` : a.name}
                </option>
              ))}
          </select>
          <p className="text-xs text-muted-foreground">
            Used when you don&apos;t share a location.
          </p>
        </div>
        <label className="flex min-h-10 items-center gap-2 text-sm sm:col-span-2">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={veg}
            onChange={(e) => setVeg(e.target.checked)}
          />
          Only recommend places with a vegetarian item within my budget
        </label>
      </fieldset>
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          className="h-11 px-5"
          disabled={pending || Object.values(importance).every((v) => v === 0)}
        >
          {pending ? "Saving…" : "Save preferences"}
        </Button>
        <Button
          type="button"
          variant="outline"
          className="h-11"
          disabled={pending}
          onClick={(e) => submit(e as unknown as FormEvent<HTMLFormElement>, true)}
        >
          Reset weights to defaults
        </Button>
        <Link
          href="/recommendations"
          className={buttonVariants({ variant: "ghost", className: "h-11" })}
        >
          Back to recommendations
        </Link>
      </div>
    </form>
  );
}
