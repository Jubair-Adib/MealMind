"use client";

import {
  FACTOR_HINTS,
  FACTOR_LABELS,
  IMPORTANCE_WORDS,
  percent,
} from "@/lib/recommendation-format";
import { FACTORS, weightsFromImportance } from "@/services/recommendations";
import type { FactorValues } from "@/types/api";

/** Six 0-5 importance sliders with the live normalized weight each one becomes. */
export function ImportanceSliders({
  value,
  onChange,
  idPrefix = "imp",
}: {
  value: FactorValues;
  onChange: (value: FactorValues) => void;
  idPrefix?: string;
}) {
  const weights = weightsFromImportance(value);
  const allZero = FACTORS.every((f) => value[f] === 0);
  return (
    <div className="space-y-4">
      <ul className="grid gap-x-8 gap-y-4 sm:grid-cols-2">
        {FACTORS.map((f) => {
          const id = `${idPrefix}-${f}`;
          return (
            <li key={f} className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-2">
                <label htmlFor={id} className="text-sm font-medium">
                  {FACTOR_LABELS[f]}
                </label>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {IMPORTANCE_WORDS[value[f]]} · {percent(weights[f])} of score
                </span>
              </div>
              <input
                id={id}
                type="range"
                min={0}
                max={5}
                step={1}
                value={value[f]}
                aria-describedby={`${id}-hint`}
                aria-valuetext={`${IMPORTANCE_WORDS[value[f]]}, ${percent(weights[f])} of the score`}
                onChange={(e) => onChange({ ...value, [f]: Number(e.target.value) })}
                className="h-6 w-full cursor-pointer accent-primary"
              />
              <p id={`${id}-hint`} className="text-xs text-muted-foreground">
                {FACTOR_HINTS[f]}
              </p>
            </li>
          );
        })}
      </ul>
      {allZero ? (
        <p role="alert" className="text-sm text-destructive">
          At least one factor must matter.
        </p>
      ) : null}
    </div>
  );
}
