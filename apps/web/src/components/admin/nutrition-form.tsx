"use client";

import { useState, type FormEvent } from "react";
import { FormError, SelectField, SubmitButton, TextField } from "@/components/forms/fields";
import { NutritionFacts } from "@/components/catalog/nutrition-facts";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/services/api-client";
import { deleteNutrition, saveNutrition } from "@/services/nutrition";
import type { AdminMenuItem, NutritionBasis } from "@/types/api";

const basisOptions = [
  { value: "estimate", label: "Estimate (calculated from a cited table or recipe)" },
  { value: "verified", label: "Verified (measured or confirmed first-hand)" },
];

const num = (v: number | undefined | null) => (v === undefined || v === null ? "" : String(v));

/** Admin: nutrition per serving, always with its basis and source. */
export function NutritionForm({ item, onDone }: { item: AdminMenuItem; onDone: () => void }) {
  const n = item.nutrition ?? null;
  const [form, setForm] = useState({
    serving: n?.serving_description ?? "1 plate",
    grams: num(n?.serving_grams),
    kcal: num(n?.calories_kcal),
    protein: num(n?.protein_g),
    carbs: num(n?.carbs_g),
    fat: num(n?.fat_g),
    basis: (n?.basis ?? "estimate") as NutritionBasis,
    source: n?.source ?? "",
  });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));
  const decimal = (key: "protein" | "carbs" | "fat") => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value.replace(/[^\d.]/g, "") }));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = [form.kcal, form.protein, form.carbs, form.fat].map(Number);
    if (
      [form.kcal, form.protein, form.carbs, form.fat].some((v) => v.trim() === "") ||
      values.some(Number.isNaN)
    ) {
      setError("Enter calories, protein, carbohydrate and fat for one serving.");
      return;
    }
    if (form.source.trim().length < 3) {
      setError("Say where the values come from (e.g. the food-composition table and items used).");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await saveNutrition(item.id, {
        serving_description: form.serving.trim(),
        serving_grams: form.grams ? Number(form.grams) : null,
        calories_kcal: values[0]!,
        protein_g: values[1]!,
        carbs_g: values[2]!,
        fat_g: values[3]!,
        basis: form.basis,
        source: form.source.trim(),
      });
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save the nutrition values.");
    } finally {
      setPending(false);
    }
  }

  async function remove() {
    setError(null);
    try {
      await deleteNutrition(item.id);
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not remove the nutrition values.");
    }
  }

  const id = `nutrition-${item.id}`;
  return (
    <form
      onSubmit={submit}
      noValidate
      className="space-y-3 rounded-md bg-muted/40 p-3"
      aria-label={`Nutrition for ${item.name}`}
    >
      <FormError message={error} />
      {n ? <NutritionFacts nutrition={n} /> : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          id={`${id}-serving`}
          label="One serving is"
          value={form.serving}
          onChange={set("serving")}
          maxLength={80}
        />
        <TextField
          id={`${id}-grams`}
          label="Serving weight (g, optional)"
          inputMode="numeric"
          value={form.grams}
          onChange={(e) => setForm((f) => ({ ...f, grams: e.target.value.replace(/\D/g, "") }))}
        />
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <TextField
          id={`${id}-kcal`}
          label="Calories (kcal)"
          inputMode="numeric"
          value={form.kcal}
          onChange={(e) => setForm((f) => ({ ...f, kcal: e.target.value.replace(/\D/g, "") }))}
        />
        <TextField
          id={`${id}-protein`}
          label="Protein (g)"
          inputMode="decimal"
          value={form.protein}
          onChange={decimal("protein")}
        />
        <TextField
          id={`${id}-carbs`}
          label="Carbs (g)"
          inputMode="decimal"
          value={form.carbs}
          onChange={decimal("carbs")}
        />
        <TextField
          id={`${id}-fat`}
          label="Fat (g)"
          inputMode="decimal"
          value={form.fat}
          onChange={decimal("fat")}
        />
      </div>
      <SelectField
        id={`${id}-basis`}
        label="Basis"
        value={form.basis}
        options={basisOptions}
        onChange={(e) => setForm((f) => ({ ...f, basis: e.target.value as NutritionBasis }))}
      />
      <TextField
        id={`${id}-source`}
        label="Source"
        hint="E.g. “Bangladesh Food Composition Table 2013: boiled rice 250 g + masur dal 150 g”."
        value={form.source}
        onChange={set("source")}
        maxLength={300}
      />
      <div className="flex flex-wrap gap-2">
        <SubmitButton pending={pending} pendingLabel="Saving…">
          Save nutrition
        </SubmitButton>
        {n ? (
          <Button type="button" variant="ghost" className="h-10" onClick={() => void remove()}>
            Remove nutrition
          </Button>
        ) : null}
      </div>
    </form>
  );
}
