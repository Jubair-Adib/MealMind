import { ArrowDown, ArrowUp } from "lucide-react";
import type { MLItem } from "@/types/api";

/** Measured factor effects of the learned ranker for one place (occlusion; see API docs). */
export function MLFactors({ ml }: { ml: MLItem }) {
  const max = Math.max(...ml.factors.map((f) => Math.abs(f.effect)), 1e-9);
  return (
    <section aria-label="What moved this place in the personalised ranking" className="space-y-2">
      <h4 className="text-sm font-medium">What moved it in the personalised ranking</h4>
      {ml.factors.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No single factor stands out: the model scores this place close to a typical one.
        </p>
      ) : (
        <ul className="space-y-2">
          {ml.factors.map((f) => (
            <li key={f.key} className="text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1 font-medium">
                  {f.direction === "up" ? (
                    <ArrowUp className="size-3.5 text-primary" aria-hidden="true" />
                  ) : (
                    <ArrowDown className="size-3.5 text-destructive" aria-hidden="true" />
                  )}
                  {f.label}
                  <span className="sr-only">
                    {f.direction === "up" ? " raised its score" : " lowered its score"}
                  </span>
                </span>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {Math.round(f.share * 100)}% of effect
                </span>
              </div>
              <div className="mt-1 h-1 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                <div
                  className={`h-full rounded-full ${f.direction === "up" ? "bg-primary" : "bg-destructive/70"}`}
                  style={{ width: `${(Math.abs(f.effect) / max) * 100}%` }}
                />
              </div>
              <p className="mt-0.5 text-xs text-muted-foreground">{f.detail}</p>
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-muted-foreground">
        Each effect is how much the model&apos;s score would change if that factor were typical for
        the places it was trained on. Model inputs: stored prices, distance estimate, student
        ratings and team checklists, your preferences
        {ml.personalized ? " and your earlier choices" : ""}. Evidence:{" "}
        {Math.round(ml.in_distribution * 100)}% of inputs are within the range seen in training.
      </p>
    </section>
  );
}
