import { Calculator, Info, Sparkles } from "lucide-react";
import type { RankerInfo, RecommendationModeKey } from "@/types/api";

/**
 * Which ranker ordered the list, with a switch between the learned model and the Phase 6
 * formula. When the model is unavailable the fallback is stated plainly — never hidden.
 */
export function RankerStatus({
  ranker,
  mode,
  preferWeighted,
  onChange,
}: {
  ranker: RankerInfo | null;
  mode: RecommendationModeKey;
  preferWeighted: boolean;
  onChange: (weighted: boolean) => void;
}) {
  if (mode !== "best_overall") {
    return (
      <p className="flex items-start gap-2 text-xs text-muted-foreground">
        <Calculator className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        This mode uses its documented weighted formula. The personalised model ranks only “Best
        overall”.
      </p>
    );
  }
  const ml = ranker?.kind === "ml";
  const unavailable =
    !preferWeighted && ranker !== null && !ml && ranker.fallback_reason !== "requested_weighted";
  return (
    <div className="space-y-2" data-testid="ranker-status">
      <div
        role="radiogroup"
        aria-label="Ranking method"
        className="inline-flex rounded-full border bg-card p-0.5 text-sm"
      >
        {[
          { weighted: false, label: "Personalised (ML)", Icon: Sparkles },
          { weighted: true, label: "Weighted formula", Icon: Calculator },
        ].map(({ weighted, label, Icon }) => (
          <button
            key={label}
            type="button"
            role="radio"
            aria-checked={preferWeighted === weighted}
            onClick={() => onChange(weighted)}
            className={`inline-flex h-9 items-center gap-1.5 rounded-full px-3 transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ${preferWeighted === weighted ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"}`}
          >
            <Icon className="size-3.5" aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>
      {ml && ranker ? (
        <p className="flex items-start gap-2 rounded-md bg-accent p-3 text-sm text-accent-foreground">
          <Sparkles className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>
            <span className="font-medium">Ranked by a learned model</span> ({ranker.model_label},
            version {ranker.model_version}){" "}
            {ranker.personalization === "history"
              ? `using your preferences and ${ranker.history_sessions} earlier ${ranker.history_sessions === 1 ? "session" : "sessions"}.`
              : "using your stated preferences (no history yet: cold start)."}{" "}
            Hard filters such as your budget still apply first.
            {ranker.trained_on !== "real" ? (
              <span className="mt-1 block text-xs">
                Trained and evaluated on synthetic demonstration data only — not evidence of
                real-world accuracy.
              </span>
            ) : null}
          </span>
        </p>
      ) : null}
      {unavailable && ranker ? (
        <p
          role="status"
          className="flex items-start gap-2 rounded-(--radius-surface) border border-dashed p-3 text-sm"
          data-testid="ranker-fallback"
        >
          <Info className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span>
            <span className="font-medium">Personalised model unavailable</span> — showing the
            weighted formula instead.{" "}
            <span className="text-muted-foreground">{ranker.fallback_message}</span>
          </span>
        </p>
      ) : null}
    </div>
  );
}
