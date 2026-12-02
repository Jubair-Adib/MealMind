"use client";

import { LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { FormError, SelectField, SubmitButton, TextField } from "@/components/forms/fields";
import { useAuth } from "@/hooks/use-auth";
import {
  admissionSessionError,
  displayNameError,
  hasErrors,
  type FieldErrors,
} from "@/lib/validation";
import { ApiError } from "@/services/api-client";
import { listAcademicUnits, listResidentialHalls, updateProfile } from "@/services/profile";
import type { AcademicUnit, Residency, ResidentialHall } from "@/types/api";

const RESIDENCY_OPTIONS: { value: Residency; label: string }[] = [
  { value: "resident", label: "I live in a residential hall" },
  { value: "attached", label: "Attached to a hall, living elsewhere" },
  { value: "non_resident", label: "Not attached to a hall" },
];

const label = (item: { name: string; is_synthetic: boolean }) =>
  item.is_synthetic ? `${item.name} (DEV data)` : item.name;

export function ProfileForm() {
  const { me, refresh } = useAuth();
  const router = useRouter();
  const profile = me?.profile;
  const [units, setUnits] = useState<AcademicUnit[] | null>(null);
  const [halls, setHalls] = useState<ResidentialHall[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [form, setForm] = useState({
    displayName: profile?.display_name ?? "",
    unitId: profile?.academic_unit ? String(profile.academic_unit.id) : "",
    residency: profile?.residency ?? "",
    hallId: profile?.residential_hall ? String(profile.residential_hall.id) : "",
    session: profile?.admission_session ?? "",
  });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    Promise.all([listAcademicUnits(), listResidentialHalls()])
      .then(([u, h]) => {
        setUnits(u);
        setHalls(h);
      })
      .catch(() => setLoadError("Could not load departments and halls. Reload to try again."));
  }, []);

  const needsHall = form.residency === "resident" || form.residency === "attached";

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: FieldErrors = {
      displayName: displayNameError(form.displayName),
      unitId: form.unitId ? undefined : "Select your department or institute.",
      residency: form.residency ? undefined : "Select your residency.",
      hallId: needsHall && !form.hallId ? "Select your hall." : undefined,
      session: admissionSessionError(form.session),
    };
    setErrors(next);
    setFormError(null);
    setSaved(false);
    if (hasErrors(next)) return;
    setPending(true);
    try {
      await updateProfile({
        display_name: form.displayName.trim(),
        academic_unit_id: Number(form.unitId),
        residential_hall_id: form.hallId ? Number(form.hallId) : null,
        residency: form.residency as Residency,
        admission_session: form.session,
      });
      await refresh();
      setSaved(true);
      router.push("/account/verification");
    } catch (error) {
      if (error instanceof ApiError) {
        const fields = error.fieldErrors();
        setErrors({
          displayName: fields.display_name,
          hallId: fields.residential_hall_id,
          session: fields.admission_session,
        });
        setFormError(error.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    } finally {
      setPending(false);
    }
  }

  if (loadError) return <FormError message={loadError} />;
  if (!units || !halls) {
    return (
      <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
        <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> Loading options…
      </p>
    );
  }

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <form noValidate onSubmit={onSubmit} className="space-y-4" aria-label="Student profile">
      <FormError message={formError} />
      {saved ? (
        <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
          Profile saved.
        </p>
      ) : null}
      <TextField
        id="displayName"
        label="Display name"
        value={form.displayName}
        onChange={set("displayName")}
        error={errors.displayName}
        required
      />
      <SelectField
        id="unitId"
        label="Department or institute"
        placeholder="Select…"
        options={units.map((u) => ({ value: String(u.id), label: label(u) }))}
        value={form.unitId}
        onChange={set("unitId")}
        error={errors.unitId}
        required
      />
      <SelectField
        id="residency"
        label="Residency"
        placeholder="Select…"
        options={RESIDENCY_OPTIONS}
        value={form.residency}
        onChange={set("residency")}
        error={errors.residency}
        required
      />
      <SelectField
        id="hallId"
        label={needsHall ? "Residential hall" : "Residential hall (optional)"}
        placeholder="Select…"
        options={halls.map((h) => ({ value: String(h.id), label: label(h) }))}
        value={form.hallId}
        onChange={set("hallId")}
        error={errors.hallId}
        required={needsHall}
      />
      <TextField
        id="session"
        label="Admission session"
        placeholder="2022-23"
        inputMode="numeric"
        value={form.session}
        onChange={set("session")}
        error={errors.session}
        hint="Format YYYY-YY. Do not enter your student ID number."
        required
      />
      <SubmitButton pending={pending} pendingLabel="Saving…">
        Save profile
      </SubmitButton>
    </form>
  );
}
