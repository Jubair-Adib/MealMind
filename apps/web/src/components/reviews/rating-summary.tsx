import { Info } from "lucide-react";
import { StarDisplay } from "@/components/reviews/stars";
import { DIMENSIONS, countLabel, formatMean } from "@/lib/reviews-format";
import type { RatingSummary as Summary } from "@/types/api";

/** Overall score, 1-5 distribution and per-dimension means -- every number with its count. */
export function RatingSummary({ summary }: { summary: Summary }) {
  const total = summary.review_count;
  return (
    <div className="grid gap-6 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
      <div className="space-y-2">
        <p className="flex items-baseline gap-2">
          <span className="text-4xl font-semibold tracking-tight" data-testid="overall-mean">
            {formatMean(summary.overall.mean)}
          </span>
          <span className="text-sm text-muted-foreground">out of 5</span>
        </p>
        <StarDisplay value={summary.overall.mean ?? 0} size="lg" />
        <p className="text-sm text-muted-foreground">
          {countLabel(total, "student review")}
          {summary.verified_review_count > 0
            ? ` · ${summary.verified_review_count} by reviewers with a verified DU email`
            : ""}
        </p>
        <ol className="space-y-1 pt-1" aria-label="Overall rating distribution">
          {(["5", "4", "3", "2", "1"] as const).map((star) => {
            const n = summary.distribution[star];
            const share = total ? Math.round((n / total) * 100) : 0;
            return (
              <li key={star} className="flex items-center gap-2 text-xs">
                <span className="w-3 text-right tabular-nums">{star}</span>
                <span className="sr-only">stars:</span>
                <span
                  className="h-2 flex-1 overflow-hidden rounded-full bg-muted"
                  aria-hidden="true"
                >
                  <span
                    className="block h-full rounded-full bg-rating"
                    style={{ width: `${share}%` }}
                  />
                </span>
                <span className="w-8 text-right text-muted-foreground tabular-nums">{n}</span>
              </li>
            );
          })}
        </ol>
      </div>
      <div className="space-y-3">
        <dl className="divide-y border-y text-sm">
          {DIMENSIONS.map((d) => {
            const dim = summary[d.key];
            return (
              <div key={d.key} className="flex items-baseline justify-between gap-4 py-2.5">
                <dt className="text-muted-foreground">{d.label}</dt>
                <dd className="shrink-0 text-right">
                  <span className="font-display text-base font-bold tabular-nums">
                    {formatMean(dim.mean)}
                  </span>
                  <span className="ml-1.5 text-xs text-muted-foreground">
                    {dim.count ? countLabel(dim.count, "rating") : "no ratings yet"}
                  </span>
                </dd>
              </div>
            );
          })}
        </dl>
        <p className="flex items-start gap-2 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          <span>
            {summary.hygiene_note} Dimensions nobody rated are shown as “—”, never as good.
            {total > 0 && total < 5
              ? " Few reviews so far: treat these averages with caution."
              : ""}
          </span>
        </p>
        {summary.synthetic_review_count > 0 ? (
          <p className="text-xs text-muted-foreground">
            {summary.synthetic_review_count === total
              ? "All reviews here are synthetic demonstration data written by a generator, not by real students."
              : `${countLabel(summary.synthetic_review_count, "review")} here are synthetic test data.`}
          </p>
        ) : null}
      </div>
    </div>
  );
}
