import { Clock, Users } from "lucide-react";
import { cn } from "@/lib/utils";
import type { CrowdLevel, CrowdStatus, WaitBand } from "@/types/api";

export const LEVELS: { id: CrowdLevel; label: string; hint: string }[] = [
  { id: "low", label: "Low", hint: "Seats free, short or no queue" },
  { id: "moderate", label: "Moderate", hint: "Some queue, a few seats" },
  { id: "busy", label: "Busy", hint: "Long queue, hard to find a seat" },
];
export const BANDS: { id: WaitBand; label: string }[] = [
  { id: "under_5", label: "Under 5 min" },
  { id: "5_to_10", label: "5–10 min" },
  { id: "10_to_20", label: "10–20 min" },
  { id: "over_20", label: "Over 20 min" },
];
const LEVEL_LABEL = Object.fromEntries(LEVELS.map((l) => [l.id, l.label])) as Record<
  CrowdLevel,
  string
>;
/** Leaf, teal, ink: never red (red is for errors only). Length + label carry the level too. */
const LEVEL_STYLE: Record<CrowdLevel, { bar: string; text: string; fill: number }> = {
  low: { bar: "bg-leaf", text: "text-leaf", fill: 1 },
  moderate: { bar: "bg-teal", text: "text-teal", fill: 2 },
  busy: { bar: "bg-foreground", text: "text-foreground", fill: 3 },
};

export function waitLabel(s: Pick<CrowdStatus, "wait_min_minutes" | "wait_max_minutes">): string {
  if (s.wait_min_minutes === null) return "";
  if (s.wait_max_minutes === null) return `over ${s.wait_min_minutes} min`;
  if (s.wait_min_minutes === 0) return `under ${s.wait_max_minutes} min`;
  return `${s.wait_min_minutes}–${s.wait_max_minutes} min`;
}

export function ageLabel(minutes: number | null): string {
  if (minutes === null) return "";
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const h = Math.floor(minutes / 60);
  return h < 24 ? `${h} h ago` : `${Math.floor(h / 24)} d ago`;
}

export function basisLabel(s: CrowdStatus): string {
  if (s.source === "staff") return "Updated by canteen staff";
  return `From ${s.reports} student report${s.reports === 1 ? "" : "s"} (${s.confidence} confidence)`;
}

/** Three-step bar + level label + waiting time. Only call with a live status. */
export function CrowdMeter({ status, className }: { status: CrowdStatus; className?: string }) {
  if (!status.live || !status.level) return null;
  const style = LEVEL_STYLE[status.level];
  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className={cn("flex items-center gap-1.5 font-semibold", style.text)}>
          <Users className="size-4" aria-hidden="true" />
          {LEVEL_LABEL[status.level]}
        </span>
        <span className="flex items-center gap-1.5 text-sm">
          <Clock className="size-4 text-muted-foreground" aria-hidden="true" />
          <span className="text-muted-foreground">Est. wait</span>
          <span className="font-semibold tabular-nums">{waitLabel(status)}</span>
        </span>
      </div>
      <div className="flex gap-1" aria-hidden="true">
        {[1, 2, 3].map((i) => (
          <span
            key={i}
            className={cn("h-2 flex-1 rounded-full", i <= style.fill ? style.bar : "bg-muted")}
          />
        ))}
      </div>
    </div>
  );
}
