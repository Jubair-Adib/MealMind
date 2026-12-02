"use client";

import { useState, type FormEvent } from "react";
import {
  FormError,
  SelectField,
  SubmitButton,
  TextField,
  TextareaField,
} from "@/components/forms/fields";
import { dhakaLocalToIso, nowDhakaLocal, optional } from "@/lib/admin-options";
import { ApiError } from "@/services/api-client";
import { createObservation } from "@/services/admin-catalog";

const ratingOptions = [1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: String(n) }));
const yesNo = [
  { value: "yes", label: "Yes" },
  { value: "no", label: "No" },
];
const tri = (v: string): boolean | null => (v === "" ? null : v === "yes");

export function ObservationForm({ placeId, onSaved }: { placeId: string; onSaved: () => void }) {
  const empty = {
    observed: nowDhakaLocal(),
    collector: "",
    hygiene: "",
    environment: "",
    handwashing: "",
    water: "",
    seating: "",
    shade: "",
    notes: "",
  };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [pending, setPending] = useState(false);
  const set = (key: keyof typeof empty) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDone(false);
    if (
      ![
        form.hygiene,
        form.environment,
        form.handwashing,
        form.water,
        form.seating,
        form.shade,
      ].some(Boolean)
    ) {
      setError("Record at least one observation.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await createObservation(placeId, {
        observed_at: dhakaLocalToIso(form.observed),
        collector_code: optional(form.collector),
        hygiene_rating: form.hygiene ? Number(form.hygiene) : null,
        environment_rating: form.environment ? Number(form.environment) : null,
        handwashing_available: tri(form.handwashing),
        drinking_water_visible: tri(form.water),
        seating_available: tri(form.seating),
        shaded_or_indoor: tri(form.shade),
        notes: optional(form.notes),
        data_source: "field_survey",
      });
      setForm(empty);
      setDone(true);
      onSaved();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-3" aria-label="Record field observation">
      <p className="text-sm text-muted-foreground">
        Use the rubric in docs/DATA_COLLECTION.md. Leave anything you did not assess empty. This is
        a team observation, not a student rating or an official inspection.
      </p>
      <FormError message={error} />
      {done ? (
        <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
          Observation saved.
        </p>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          id="obs-observed"
          label="Observed at (Dhaka time)"
          type="datetime-local"
          value={form.observed}
          onChange={set("observed")}
        />
        <TextField
          id="obs-collector"
          label="Collector code"
          value={form.collector}
          onChange={set("collector")}
          hint="A code like C07 — never a name."
          maxLength={32}
        />
        <SelectField
          id="obs-hygiene"
          label="Hygiene checklist (1–5)"
          placeholder="Not assessed"
          value={form.hygiene}
          options={ratingOptions}
          onChange={set("hygiene")}
        />
        <SelectField
          id="obs-environment"
          label="Environment checklist (1–5)"
          placeholder="Not assessed"
          value={form.environment}
          options={ratingOptions}
          onChange={set("environment")}
        />
        <SelectField
          id="obs-handwashing"
          label="Handwashing available"
          placeholder="Not checked"
          value={form.handwashing}
          options={yesNo}
          onChange={set("handwashing")}
        />
        <SelectField
          id="obs-water"
          label="Drinking water visible"
          placeholder="Not checked"
          value={form.water}
          options={yesNo}
          onChange={set("water")}
        />
        <SelectField
          id="obs-seating"
          label="Seating available"
          placeholder="Not checked"
          value={form.seating}
          options={yesNo}
          onChange={set("seating")}
        />
        <SelectField
          id="obs-shade"
          label="Shaded or indoor"
          placeholder="Not checked"
          value={form.shade}
          options={yesNo}
          onChange={set("shade")}
        />
      </div>
      <TextareaField
        id="obs-notes"
        label="Notes (factual, no personal data)"
        rows={2}
        value={form.notes}
        onChange={set("notes")}
        maxLength={1000}
      />
      <SubmitButton pending={pending} pendingLabel="Saving…">
        Save observation
      </SubmitButton>
    </form>
  );
}
