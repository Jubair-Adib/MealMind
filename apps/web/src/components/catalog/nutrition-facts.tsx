import { BadgeCheck, Calculator } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Nutrition } from "@/types/api";

const grams = (g: number) => `${Number.isInteger(g) ? g : g.toFixed(1)} g`;

/** "Estimate" or "Verified", always with the source on hover and for screen readers. */
export function NutritionBasisBadge({ nutrition }: { nutrition: Nutrition }) {
  const verified = nutrition.basis === "verified";
  const Icon = verified ? BadgeCheck : Calculator;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-xs font-medium",
        verified ? "border-leaf/40 text-leaf" : "border-border text-muted-foreground",
      )}
      title={`Source: ${nutrition.source}`}
    >
      <Icon className="size-3" aria-hidden="true" />
      {verified ? "Verified nutrition" : "Nutrition estimate"}
    </span>
  );
}

/** Calories, protein, carbohydrate and fat per serving, plus the basis and source. */
export function NutritionFacts({
  nutrition,
  compact = false,
  className,
}: {
  nutrition: Nutrition;
  compact?: boolean;
  className?: string;
}) {
  const facts = [
    { label: "Calories", value: `${nutrition.calories_kcal} kcal` },
    { label: "Protein", value: grams(nutrition.protein_g) },
    { label: "Carbs", value: grams(nutrition.carbs_g) },
    { label: "Fat", value: grams(nutrition.fat_g) },
  ];
  const serving = `per ${nutrition.serving_description}${
    nutrition.serving_grams ? ` (about ${nutrition.serving_grams} g)` : ""
  }`;
  if (compact) {
    return (
      <span className={cn("inline-flex flex-wrap items-center gap-x-2 gap-y-1", className)}>
        <span>
          {nutrition.calories_kcal} kcal · {grams(nutrition.protein_g)} protein ·{" "}
          {grams(nutrition.carbs_g)} carbs · {grams(nutrition.fat_g)} fat {serving}
        </span>
        <NutritionBasisBadge nutrition={nutrition} />
      </span>
    );
  }
  return (
    <div className={cn("space-y-2", className)}>
      <dl className="grid grid-cols-4 gap-px overflow-hidden rounded-md border bg-border text-center">
        {facts.map((f) => (
          <div key={f.label} className="bg-card px-1 py-2">
            <dt className="text-xs text-muted-foreground">{f.label}</dt>
            <dd className="text-sm font-semibold tabular-nums">{f.value}</dd>
          </div>
        ))}
      </dl>
      <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span>{serving[0]!.toUpperCase() + serving.slice(1)}</span>
        <NutritionBasisBadge nutrition={nutrition} />
      </p>
      <p className="text-xs break-words text-muted-foreground">Source: {nutrition.source}</p>
    </div>
  );
}
