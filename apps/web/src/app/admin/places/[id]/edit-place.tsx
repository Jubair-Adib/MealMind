"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { MenuManager } from "@/components/admin/menu-manager";
import { ObservationForm } from "@/components/admin/observation-form";
import { PlaceForm } from "@/components/admin/place-form";
import { DevDataBadge, PlaceStatusBadge, VisibilityBadge } from "@/components/catalog/badges";
import { ErrorState } from "@/components/catalog/states";
import { FormError, TextField } from "@/components/forms/fields";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SOURCE_LABELS, formatDate, verificationLine } from "@/lib/catalog-format";
import { ApiError } from "@/services/api-client";
import {
  getAdminPlace,
  placeLifecycle,
  updatePlace,
  verifyPlace,
  type LifecycleAction,
} from "@/services/admin-catalog";
import type { AdminPlace } from "@/types/api";

const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.");

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="space-y-3 border-t pt-6">
      <h2 id={id} className="text-lg font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

export function EditPlace() {
  const { id } = useParams<{ id: string }>();
  const [place, setPlace] = useState<AdminPlace | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [obsVersion, setObsVersion] = useState(0);

  const load = useCallback(() => {
    getAdminPlace(id)
      .then(setPlace)
      .catch((e: unknown) => setLoadError(message(e)));
  }, [id]);
  useEffect(load, [load]);

  async function lifecycle(action: LifecycleAction) {
    setActionError(null);
    try {
      setPlace(await placeLifecycle(id, action));
    } catch (e) {
      setActionError(message(e));
    }
  }

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActionError(null);
    try {
      setPlace(await verifyPlace(id, note.trim()));
      setNote("");
    } catch (e) {
      setActionError(message(e));
    }
  }

  if (loadError) return <ErrorState message={loadError} onRetry={load} />;
  if (!place) return <Skeleton className="h-64 w-full" />;
  const archived = place.visibility === "archived";

  return (
    <div className="space-y-6">
      <Link href="/admin/places" className="text-sm text-muted-foreground hover:text-foreground">
        ← All places
      </Link>
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">{place.name}</h1>
          <VisibilityBadge visibility={place.visibility} />
          <PlaceStatusBadge status={place.status} />
          {place.is_synthetic ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
        </div>
        <p className="text-sm text-muted-foreground">
          {verificationLine(place.verification_status, place.last_verified_at)} · Source:{" "}
          {SOURCE_LABELS[place.data_source]} · Created {formatDate(place.created_at)} · Updated{" "}
          {formatDate(place.updated_at)}
        </p>
        <FormError message={actionError} />
        <div className="flex flex-wrap gap-2">
          {place.visibility === "draft" ? (
            <Button className="h-10" onClick={() => lifecycle("publish")}>
              Publish place
            </Button>
          ) : null}
          {place.visibility === "published" ? (
            <>
              <Button variant="outline" className="h-10" onClick={() => lifecycle("unpublish")}>
                Unpublish place
              </Button>
              <Link
                href={`/places/${place.slug}`}
                className={buttonVariants({ variant: "outline", className: "h-10" })}
              >
                View public page
              </Link>
            </>
          ) : null}
          {archived ? (
            <Button className="h-10" onClick={() => lifecycle("restore")}>
              Restore place
            </Button>
          ) : (
            <Button variant="destructive" className="h-10" onClick={() => lifecycle("archive")}>
              Archive place
            </Button>
          )}
        </div>
      </header>

      <Section id="verify-heading" title="Verification">
        <form onSubmit={verify} className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex-1">
            <TextField
              id="verify-note"
              label="What did you check?"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              hint="e.g. 'Visited 20 Nov, details confirmed with manager'"
              maxLength={300}
            />
          </div>
          <Button type="submit" className="h-10" disabled={note.trim().length < 3 || archived}>
            Mark details verified
          </Button>
        </form>
      </Section>

      <Section id="details-heading" title="Details">
        <PlaceForm
          key={place.updated_at}
          initial={place}
          submitLabel="Save changes"
          onSubmit={async (input) => setPlace(await updatePlace(id, input))}
        />
      </Section>

      <Section id="menu-heading" title="Menu and prices">
        <MenuManager placeId={id} archived={archived} />
      </Section>

      <Section id="obs-heading" title="Field observations">
        <p className="text-sm">
          {place.observations.count} recorded
          {place.observations.latest_observed_at
            ? `, latest ${formatDate(place.observations.latest_observed_at)}`
            : ""}
          .
        </p>
        <ObservationForm
          key={obsVersion}
          placeId={id}
          onSaved={() => {
            setObsVersion((v) => v + 1);
            load();
          }}
        />
      </Section>
    </div>
  );
}
