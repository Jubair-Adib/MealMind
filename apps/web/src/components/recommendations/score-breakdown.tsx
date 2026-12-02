import { FACTOR_LABELS, percent } from "@/lib/recommendation-format";
import type { RecommendationExplanation, ScoreComponent } from "@/types/api";

const STATUS_TEXT: Record<ScoreComponent["status"], string> = {
  observed: "",
  estimated: "estimated",
  not_used: "not used",
};

/** Factor-level breakdown: each bar is the factor's 0-1 score; the share is its weight. */
export function ScoreBreakdown({
  components,
  explanation,
}: {
  components: ScoreComponent[];
  explanation: RecommendationExplanation;
}) {
  const lines: [string, string][] = [
    ["Price", explanation.price],
    ["Distance", explanation.distance],
    ["Food quality", explanation.quality],
    ["Hygiene", explanation.hygiene],
    ["Environment", explanation.environment],
    ["Reviews", explanation.reviews],
  ];
  return (
    <div className="space-y-4">
      <table className="w-full text-sm">
        <caption className="sr-only">Score by factor</caption>
        <thead>
          <tr className="text-left text-xs text-muted-foreground">
            <th scope="col" className="pb-1 font-normal">
              Factor
            </th>
            <th scope="col" className="pb-1 font-normal">
              Factor score
            </th>
            <th scope="col" className="pb-1 pl-3 text-right font-normal">
              Weight
            </th>
            <th scope="col" className="pb-1 pl-3 text-right font-normal">
              Adds
            </th>
          </tr>
        </thead>
        <tbody>
          {components.map((c) => (
            <tr key={c.key} className={c.status === "not_used" ? "text-muted-foreground" : ""}>
              <th scope="row" className="py-1 pr-2 text-left font-normal whitespace-nowrap">
                {FACTOR_LABELS[c.key]}
                {STATUS_TEXT[c.status] ? (
                  <span className="ml-1 text-xs text-muted-foreground">
                    ({STATUS_TEXT[c.status]})
                  </span>
                ) : null}
              </th>
              <td className="w-1/2 py-1 pr-2">
                <span className="flex items-center gap-2">
                  <span
                    className="h-2 flex-1 overflow-hidden rounded-full bg-muted"
                    aria-hidden="true"
                  >
                    <span
                      className={`block h-full rounded-full ${c.status === "estimated" ? "bg-muted-foreground/50" : "bg-primary"}`}
                      style={{ width: c.status === "not_used" ? 0 : `${c.value * 100}%` }}
                    />
                  </span>
                  <span className="w-9 text-right tabular-nums">
                    {c.status === "not_used" ? "—" : percent(c.value)}
                  </span>
                </span>
              </td>
              <td className="py-1 pl-3 text-right tabular-nums">{percent(c.weight)}</td>
              <td className="py-1 pl-3 text-right tabular-nums">
                {c.status === "not_used" ? "—" : `+${(c.contribution * 100).toFixed(1)}`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <dl className="space-y-1.5 text-sm">
        {lines.map(([label, text]) => (
          <div key={label}>
            <dt className="sr-only">{label}</dt>
            <dd className="text-muted-foreground">{text}</dd>
          </div>
        ))}
      </dl>
      {explanation.missing.length ? (
        <p className="rounded-md bg-muted p-2 text-xs">
          Missing data: {explanation.missing.join(", ")}. Missing ratings use a typical value and
          count with low confidence; they are never treated as zero.
        </p>
      ) : null}
    </div>
  );
}
