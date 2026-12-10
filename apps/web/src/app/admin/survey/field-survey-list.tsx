"use client";

import { useEffect, useState } from "react";
import { ErrorState } from "@/components/catalog/states";
import { Skeleton } from "@/components/ui/skeleton";
import { getFieldSurveyCandidates } from "@/services/survey";
import type { FieldSurveyCandidates } from "@/types/survey";

export function FieldSurveyList() {
  const [data, setData] = useState<FieldSurveyCandidates | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    getFieldSurveyCandidates()
      .then((d) => {
        if (live) setData(d);
      })
      .catch(() => {
        if (live) setError("The field list could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [attempt]);
  const load = () => {
    setError(null);
    setAttempt((a) => a + 1);
  };

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!data) return <Skeleton className="h-64 w-full" aria-label="Loading field list" />;
  return (
    <div className="space-y-3">
      <p className="rounded-md border-l-4 border-teal bg-muted/60 p-3 text-sm">{data.note}</p>
      <div className="relative overflow-x-auto rounded-lg border">
        <table className="w-full min-w-[36rem] text-left text-sm">
          <caption className="sr-only">
            Places named by {data.n} survey respondents, most mentioned first
          </caption>
          <thead className="bg-muted/60">
            <tr>
              <th scope="col" className="px-3 py-2 font-semibold">
                Place (from free-text answers)
              </th>
              <th scope="col" className="px-3 py-2 font-semibold">
                Area
              </th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">
                Students
              </th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">
                As go-to
              </th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">
                As nearest
              </th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {data.places.map((p) => (
              <tr key={p.label}>
                <td className="px-3 py-2">{p.label}</td>
                <td className="px-3 py-2 text-muted-foreground">{p.area_hint ?? "—"}</td>
                <td className="px-3 py-2 text-right tabular-nums">{p.respondents}</td>
                <td className="px-3 py-2 text-right tabular-nums">{p.as_go_to ?? "<5"}</td>
                <td className="px-3 py-2 text-right tabular-nums">{p.as_nearest ?? "<5"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        {data.unmatched_answers} answer(s) named no recognisable place. {data.suppressed_places}{" "}
        place(s) named by fewer than five students are left out; counts below five show as
        &ldquo;&lt;5&rdquo;. Out of {data.n} respondents.
      </p>
    </div>
  );
}
