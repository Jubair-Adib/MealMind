"use client";

import { useEffect, useState, type FormEvent } from "react";
import {
  FormError,
  SelectField,
  SubmitButton,
  TextField,
  TextareaField,
} from "@/components/forms/fields";
import { optional, sourceOptions, statusOptions } from "@/lib/admin-options";
import { ApiError } from "@/services/api-client";
import { listAreas, listPlaceCategories } from "@/services/catalog";
import type {
  AdminLocationMethod,
  AdminPlace,
  Area,
  Category,
  DataSource,
  PlaceInput,
  PlaceStatus,
} from "@/types/api";

const METHOD_OPTIONS: { value: AdminLocationMethod; label: string }[] = [
  { value: "gps_phone", label: "Phone GPS at the entrance" },
  { value: "gps_device", label: "Dedicated GPS device" },
  { value: "surveyed_other", label: "Other on-site survey" },
];

function adminMethod(value: string | null | undefined): AdminLocationMethod | "" {
  return METHOD_OPTIONS.some((m) => m.value === value) ? (value as AdminLocationMethod) : "";
}

export function PlaceForm({
  initial,
  submitLabel,
  onSubmit,
}: {
  initial?: AdminPlace;
  submitLabel: string;
  onSubmit: (input: PlaceInput) => Promise<void>;
}) {
  const [areas, setAreas] = useState<Area[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [form, setForm] = useState({
    name: initial?.name ?? "",
    category: initial?.category.slug ?? "",
    area: initial?.area?.slug ?? "",
    status: (initial?.status ?? "active") as PlaceStatus,
    source: (initial?.data_source === "synthetic_seed" ? "" : (initial?.data_source ?? "")) as
      DataSource | "",
    address: initial?.address ?? "",
    hours: initial?.opening_hours_note ?? "",
    phone: initial?.contact_phone ?? "",
    lat: initial?.latitude?.toString() ?? "",
    lon: initial?.longitude?.toString() ?? "",
    method: adminMethod(initial?.location_method),
    accuracy: initial?.location_accuracy_m?.toString() ?? "",
    description: initial?.description ?? "",
    sourceNote: initial?.source_note ?? "",
    ref: initial?.external_ref ?? "",
  });
  const [errors, setErrors] = useState<Record<string, string | undefined>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    listAreas()
      .then(setAreas)
      .catch(() => undefined);
    listPlaceCategories()
      .then(setCategories)
      .catch(() => undefined);
  }, []);

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const lat = form.lat.trim() ? Number(form.lat) : null;
    const lon = form.lon.trim() ? Number(form.lon) : null;
    const accuracy = form.accuracy.trim() ? Number(form.accuracy) : null;
    const hasCoords = lat !== null || lon !== null;
    const next: Record<string, string | undefined> = {
      name: form.name.trim().length >= 2 ? undefined : "Enter the name (2+ characters).",
      category: form.category ? undefined : "Choose a type.",
      source: form.source ? undefined : "Say where this information comes from.",
      lat:
        (lat === null) !== (lon === null)
          ? "Enter both latitude and longitude, or neither."
          : lat !== null && Number.isNaN(lat)
            ? "Latitude must be a number."
            : undefined,
      lon: lon !== null && Number.isNaN(lon) ? "Longitude must be a number." : undefined,
      method: hasCoords && !form.method ? "Say how the coordinates were measured." : undefined,
      accuracy:
        accuracy !== null && !(Number.isInteger(accuracy) && accuracy >= 1 && accuracy <= 500)
          ? "Accuracy must be a whole number of meters (1–500)."
          : undefined,
    };
    setErrors(next);
    setFormError(null);
    setSaved(false);
    if (Object.values(next).some(Boolean)) return;
    setPending(true);
    try {
      await onSubmit({
        name: form.name.trim(),
        category_slug: form.category,
        area_slug: form.area || null,
        status: form.status,
        data_source: form.source as DataSource,
        address_text: optional(form.address),
        opening_hours_note: optional(form.hours),
        contact_phone: optional(form.phone),
        latitude: lat,
        longitude: lon,
        location_method: hasCoords ? (form.method as AdminLocationMethod) : null,
        location_accuracy_m: hasCoords ? accuracy : null,
        // Keep the original survey date when the position itself was not changed.
        location_observed_at:
          hasCoords && lat === initial?.latitude && lon === initial?.longitude
            ? (initial?.location_observed_at ?? null)
            : null,
        description: optional(form.description),
        source_note: optional(form.sourceNote),
        external_ref: optional(form.ref),
      });
      setSaved(true);
    } catch (e) {
      if (e instanceof ApiError) {
        const f = e.fieldErrors();
        setErrors({
          name: f.name,
          category: f.category_slug,
          lat: f.latitude ?? f.body,
          method: f.location_method,
          accuracy: f.location_accuracy_m,
          phone: f.contact_phone,
          ref: f.external_ref,
        });
        setFormError(e.message);
      } else setFormError("Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form noValidate onSubmit={submit} className="space-y-4" aria-label="Place details">
      <FormError message={formError} />
      {saved ? (
        <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
          Saved.
        </p>
      ) : null}
      <TextField
        id="name"
        label="Name"
        value={form.name}
        onChange={set("name")}
        error={errors.name}
        maxLength={160}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          id="category"
          label="Type"
          placeholder="Select…"
          value={form.category}
          onChange={set("category")}
          error={errors.category}
          options={categories.map((c) => ({ value: c.slug, label: c.name }))}
        />
        <SelectField
          id="area"
          label="Campus area"
          placeholder="Not set"
          value={form.area}
          onChange={set("area")}
          options={areas.map((a) => ({ value: a.slug, label: a.name }))}
        />
        <SelectField
          id="status"
          label="Operational status"
          value={form.status}
          onChange={set("status")}
          options={statusOptions}
        />
        <SelectField
          id="source"
          label="Information source"
          placeholder="Select…"
          value={form.source}
          onChange={set("source")}
          error={errors.source}
          options={sourceOptions}
        />
      </div>
      <TextField
        id="address"
        label="Address (landmark-based)"
        value={form.address}
        onChange={set("address")}
        maxLength={300}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          id="hours"
          label="Opening hours"
          value={form.hours}
          onChange={set("hours")}
          maxLength={300}
        />
        <TextField
          id="phone"
          label="Public business phone"
          inputMode="tel"
          value={form.phone}
          onChange={set("phone")}
          error={errors.phone}
          hint="Only with the owner's consent."
          maxLength={32}
        />
        <TextField
          id="lat"
          label="Latitude"
          inputMode="decimal"
          value={form.lat}
          onChange={set("lat")}
          error={errors.lat}
          hint="Measured on site, e.g. 23.7340"
        />
        <TextField
          id="lon"
          label="Longitude"
          inputMode="decimal"
          value={form.lon}
          onChange={set("lon")}
          error={errors.lon}
          hint="e.g. 90.3920"
        />
        <SelectField
          id="method"
          label="How the location was measured"
          placeholder="Select… (required with coordinates)"
          value={form.method}
          onChange={set("method")}
          error={errors.method}
          options={METHOD_OPTIONS}
        />
        <TextField
          id="accuracy"
          label="GPS accuracy (m)"
          inputMode="numeric"
          value={form.accuracy}
          onChange={set("accuracy")}
          error={errors.accuracy}
          hint="The ± value your GPS app showed; optional."
        />
      </div>
      <TextareaField
        id="description"
        label="Description"
        rows={3}
        value={form.description}
        onChange={set("description")}
        maxLength={2000}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          id="sourceNote"
          label="Source note"
          value={form.sourceNote}
          onChange={set("sourceNote")}
          maxLength={500}
          hint="e.g. 'Menu board seen on 20 Nov'"
        />
        <TextField
          id="ref"
          label="Dataset reference (place_ref)"
          value={form.ref}
          onChange={set("ref")}
          error={errors.ref}
          maxLength={64}
          hint="Links this record to CSV imports."
        />
      </div>
      <SubmitButton pending={pending} pendingLabel="Saving…">
        {submitLabel}
      </SubmitButton>
    </form>
  );
}
