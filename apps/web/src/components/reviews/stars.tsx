"use client";

import { Star } from "lucide-react";
import { useId, useRef, type KeyboardEvent } from "react";
import { cn } from "@/lib/utils";

export const RATING_WORDS = ["", "Poor", "Below average", "Okay", "Good", "Excellent"] as const;

/** Read-only stars; fractional values fill partially. Always paired with a text value. */
export function StarDisplay({
  value,
  size = "sm",
  className,
}: {
  value: number;
  size?: "sm" | "lg";
  className?: string;
}) {
  const px = size === "lg" ? "size-5" : "size-3.5";
  return (
    <span className={cn("inline-flex items-center gap-0.5", className)} aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => {
        const fill = Math.max(0, Math.min(1, value - (n - 1)));
        return (
          <span key={n} className={cn("relative inline-block", px)}>
            <Star className={cn("absolute inset-0 text-border", px)} strokeWidth={1.5} />
            <span className="absolute inset-0 overflow-hidden" style={{ width: `${fill * 100}%` }}>
              <Star className={cn("fill-rating text-rating", px)} strokeWidth={1.5} />
            </span>
          </span>
        );
      })}
    </span>
  );
}

/**
 * 1-5 star input as an accessible radio group: arrow keys move the choice, each star is a
 * 44 px touch target, and an optional rating can be cleared.
 */
export function StarInput({
  label,
  value,
  onChange,
  required = false,
  hint,
  error,
}: {
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  required?: boolean;
  hint?: string;
  error?: string;
}) {
  const id = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const current = value ?? 0;
    let next: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowUp") next = Math.min(5, current + 1);
    if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = Math.max(1, current - 1);
    if (event.key === "Home") next = 1;
    if (event.key === "End") next = 5;
    if (next !== null) {
      event.preventDefault();
      onChange(next);
      refs.current[next - 1]?.focus();
    }
  }

  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between gap-2">
        <span id={`${id}-label`} className="text-sm font-medium">
          {label}
          {required ? <span className="text-muted-foreground"> (required)</span> : null}
        </span>
        <span className="text-xs text-muted-foreground" aria-live="polite">
          {value ? RATING_WORDS[value] : required ? "" : "Not rated"}
        </span>
      </div>
      <div
        role="radiogroup"
        aria-labelledby={`${id}-label`}
        aria-describedby={hint || error ? `${id}-hint` : undefined}
        aria-required={required}
        aria-invalid={error ? true : undefined}
        className="flex items-center"
        onKeyDown={onKeyDown}
      >
        {[1, 2, 3, 4, 5].map((n) => {
          const checked = value === n;
          const focusable = value ? checked : n === 1;
          return (
            <button
              key={n}
              ref={(el) => {
                refs.current[n - 1] = el;
              }}
              type="button"
              role="radio"
              aria-checked={checked}
              aria-label={`${n} star${n > 1 ? "s" : ""} — ${RATING_WORDS[n]}`}
              tabIndex={focusable ? 0 : -1}
              onClick={() => onChange(n)}
              className="flex size-11 items-center justify-center rounded-md transition-transform outline-none focus-visible:ring-3 focus-visible:ring-ring/50 active:scale-95"
            >
              <Star
                className={cn(
                  "size-7 transition-colors",
                  value !== null && n <= value ? "fill-rating text-rating" : "text-input",
                )}
                strokeWidth={1.5}
                aria-hidden="true"
              />
            </button>
          );
        })}
        {!required && value !== null ? (
          <button
            type="button"
            onClick={() => onChange(null)}
            className="ml-1 h-11 rounded-md px-2 text-xs text-muted-foreground underline-offset-4 hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            Clear
          </button>
        ) : null}
      </div>
      {hint || error ? (
        <p
          id={`${id}-hint`}
          className={cn("text-xs", error ? "text-destructive" : "text-muted-foreground")}
        >
          {error ?? hint}
        </p>
      ) : null}
    </div>
  );
}
