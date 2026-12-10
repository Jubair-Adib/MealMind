import type { ReactNode } from "react";

/** A headline number with its label and an optional hint (canteen dashboard and forecast). */
export function Tile({
  label,
  value,
  unit,
  hint,
  emphasis = false,
}: {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: string;
  emphasis?: boolean;
}) {
  return (
    <div
      className={
        emphasis
          ? "rounded-lg border-2 border-primary bg-card p-4"
          : "rounded-(--radius-surface) border bg-card p-4"
      }
    >
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 font-heading text-3xl font-semibold tabular-nums">
        {value}
        {unit ? (
          <span className="ml-1.5 text-base font-medium text-muted-foreground">{unit}</span>
        ) : null}
      </p>
      {hint ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}
