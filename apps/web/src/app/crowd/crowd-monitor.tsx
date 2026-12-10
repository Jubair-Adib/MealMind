"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { CrowdMeter, ageLabel, basisLabel } from "@/components/crowd/crowd-meter";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/services/api-client";
import { getCrowd } from "@/services/crowd";
import type { CrowdList, CrowdPlace } from "@/types/api";

export const REFRESH_MS = 60_000;

export function CrowdMonitor() {
  const [tick, setTick] = useState(0);
  const [data, setData] = useState<CrowdList | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Refresh every minute while the page is open: a live status goes stale fast.
  useEffect(() => {
    const id = setInterval(() => {
      if (document.visibilityState === "visible") setTick((t) => t + 1);
    }, REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    getCrowd(ctrl.signal)
      .then((d) => {
        if (ctrl.signal.aborted || !d) return;
        setData(d);
        setError(null);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError(e instanceof ApiError ? e.message : "Could not load the crowd monitor.");
      });
    return () => ctrl.abort();
  }, [tick]);

  if (error && !data) return <ErrorState message={error} onRetry={() => setTick((t) => t + 1)} />;
  if (!data) return <Skeleton className="h-72 w-full rounded-lg" />;

  return (
    <div className="space-y-8">
      <section aria-labelledby="crowd-live" className="space-y-3">
        <h2 id="crowd-live" className="text-lg font-semibold">
          Live now <span className="font-normal text-muted-foreground">· quietest first</span>
        </h2>
        {data.live.length === 0 ? (
          <EmptyState
            title="No live reports right now"
            action={
              <Link href="/places" className="text-sm font-medium text-teal underline">
                Find a place to report
              </Link>
            }
          >
            Nobody has reported a crowd in the last {data.live_minutes} minutes. At a place? Open
            its page and tell others how busy it is.
          </EmptyState>
        ) : (
          <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {data.live.map((p) => (
              <li key={p.id}>
                <CrowdCard place={p} />
              </li>
            ))}
          </ul>
        )}
      </section>

      {data.not_live.length > 0 ? (
        <section aria-labelledby="crowd-old" className="space-y-3">
          <h2 id="crowd-old" className="text-lg font-semibold">
            Not live
          </h2>
          <p className="text-sm text-muted-foreground">
            Reported earlier today, but nothing in the last {data.live_minutes} minutes, so no
            current status is shown.
          </p>
          <ul className="divide-y rounded-(--radius-surface) border bg-card">
            {data.not_live.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3">
                <Link href={`/places/${p.slug}`} className="font-medium hover:underline">
                  {p.name}
                </Link>
                {p.synthetic_dataset ? <DevDataBadge dataset={p.synthetic_dataset} /> : null}
                <span className="text-sm text-muted-foreground sm:ml-auto">
                  Last report {ageLabel(p.status.age_minutes)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <p className="text-xs text-muted-foreground">
        Waiting times are estimates from reports, not measurements. A canteen staff update decides
        the status on its own; otherwise each student&rsquo;s latest report counts once and the
        middle value is shown (ties go to the busier side). Reports older than {data.live_minutes}{" "}
        minutes are never shown as live. Updates every minute.
      </p>
    </div>
  );
}

function CrowdCard({ place }: { place: CrowdPlace }) {
  const s = place.status;
  return (
    <article className="flex h-full flex-col gap-3 rounded-(--radius-surface) border bg-card p-4">
      <div className="min-w-0">
        <p className="flex flex-wrap items-center gap-2 font-semibold">
          <Link href={`/places/${place.slug}`} className="break-words hover:underline">
            {place.name}
          </Link>
          {place.synthetic_dataset ? <DevDataBadge dataset={place.synthetic_dataset} /> : null}
        </p>
        <p className="text-sm text-muted-foreground">
          {place.category_name}
          {place.area_name ? ` · ${place.area_name}` : ""}
        </p>
      </div>
      <CrowdMeter status={s} />
      <p className="mt-auto text-xs text-muted-foreground">
        {basisLabel(s)} · {ageLabel(s.age_minutes)}
      </p>
    </article>
  );
}
