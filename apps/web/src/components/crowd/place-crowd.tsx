"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import { getPlaceCrowd, reportCrowd } from "@/services/crowd";
import type { CrowdLevel, PlaceCrowd as PlaceCrowdData, WaitBand } from "@/types/api";
import { BANDS, CrowdMeter, LEVELS, ageLabel, basisLabel } from "./crowd-meter";

const choice =
  "flex cursor-pointer items-start gap-2 rounded-(--radius-surface) border bg-card px-3 py-2 text-sm transition-colors hover:border-foreground/40 has-[:checked]:border-teal has-[:checked]:bg-teal/5 has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50";

function timeOf(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Dhaka",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(new Date(iso));
}

export function PlaceCrowd({ slug }: { slug: string }) {
  const { me } = useAuth();
  const [data, setData] = useState<{ key: string; value: PlaceCrowdData } | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [level, setLevel] = useState<CrowdLevel | null>(null);
  const [band, setBand] = useState<WaitBand | null>(null);
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const key = `${slug}|${me?.user.id ?? ""}`;

  useEffect(() => {
    const ctrl = new AbortController();
    getPlaceCrowd(slug, ctrl.signal)
      .then((v) => {
        if (!ctrl.signal.aborted && v) setData({ key, value: v });
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setFailed(true);
      });
    return () => ctrl.abort();
  }, [slug, key]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!level || !band) return;
    setSending(true);
    setMessage(null);
    try {
      const v = await reportCrowd(slug, level, band);
      setData({ key, value: v });
      setOpen(false);
      setLevel(null);
      setBand(null);
      setMessage({ ok: true, text: "Thanks, your report is live for the next 30 minutes." });
    } catch (err) {
      setMessage({
        ok: false,
        text: err instanceof ApiError ? err.message : "Could not send the report.",
      });
    } finally {
      setSending(false);
    }
  }

  const current = data?.key === key ? data.value : null;
  const s = current?.status;
  const you = current?.you;

  return (
    <section aria-labelledby="crowd-heading" className="space-y-3">
      <h2 id="crowd-heading" className="text-xl font-bold">
        Crowd right now
      </h2>
      {failed && !current ? (
        <p className="text-sm text-muted-foreground">The crowd status could not be loaded.</p>
      ) : !s ? (
        <Skeleton className="h-16 w-full rounded-lg" />
      ) : s.live ? (
        <div className="space-y-2 rounded-(--radius-surface) border bg-card p-4">
          <CrowdMeter status={s} />
          <p className="text-xs text-muted-foreground">
            {basisLabel(s)} · updated {ageLabel(s.age_minutes)}
          </p>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          No live report.{" "}
          {s.updated_at
            ? `The last report was ${ageLabel(s.age_minutes)}, too old to show as the current crowd.`
            : "Nobody has reported this place yet."}
        </p>
      )}

      {message ? (
        <p
          role={message.ok ? "status" : "alert"}
          className={cn("text-sm", message.ok ? "text-leaf" : "text-destructive")}
        >
          {message.text}
        </p>
      ) : null}

      {!current ? null : !you ? (
        <p className="text-sm">
          <Link
            href={`/login?next=${encodeURIComponent(`/places/${slug}`)}`}
            className="font-medium text-teal underline"
          >
            Sign in
          </Link>{" "}
          to report how busy it is.
        </p>
      ) : !you.can_report ? (
        <p className="text-sm text-muted-foreground">
          {you.next_report_at
            ? `Thanks for reporting. You can report here again after ${timeOf(you.next_report_at)}.`
            : you.reason}
        </p>
      ) : !open ? (
        <Button type="button" variant="outline" className="h-10" onClick={() => setOpen(true)}>
          {you.source === "staff" ? "Update crowd (staff)" : "Report the crowd here"}
        </Button>
      ) : (
        <form onSubmit={submit} className="space-y-4 rounded-(--radius-surface) border bg-card p-4">
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-semibold">How crowded is it?</legend>
            {LEVELS.map((l) => (
              <label key={l.id} className={choice}>
                <input
                  type="radio"
                  name="crowd-level"
                  value={l.id}
                  checked={level === l.id}
                  onChange={() => setLevel(l.id)}
                  className="mt-0.5 size-4 accent-teal"
                />
                <span>
                  <span className="block font-medium">{l.label}</span>
                  <span className="block text-muted-foreground">{l.hint}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-semibold">Waiting time to get food</legend>
            <div className="grid grid-cols-2 gap-2">
              {BANDS.map((b) => (
                <label key={b.id} className={choice}>
                  <input
                    type="radio"
                    name="crowd-wait"
                    value={b.id}
                    checked={band === b.id}
                    onChange={() => setBand(b.id)}
                    className="mt-0.5 size-4 accent-teal"
                  />
                  {b.label}
                </label>
              ))}
            </div>
          </fieldset>
          <p className="text-xs text-muted-foreground">
            {you.source === "staff"
              ? "As staff, your update sets the status for the next 30 minutes."
              : "Report only what you see now. One report per place every 10 minutes."}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" className="h-10" disabled={!level || !band || sending}>
              {sending ? "Sending…" : "Send report"}
            </Button>
            <Button type="button" variant="ghost" className="h-10" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
