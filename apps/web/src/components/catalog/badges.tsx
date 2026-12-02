import { Badge } from "@/components/ui/badge";
import { STATUS_LABELS, VISIBILITY_LABELS } from "@/lib/catalog-format";
import { Star } from "lucide-react";
import type { PlaceStatus, RatingBrief, SyntheticDataset, Visibility } from "@/types/api";

export function PlaceStatusBadge({ status }: { status: PlaceStatus }) {
  if (status === "active") return null;
  return (
    <Badge variant={status === "permanently_closed" ? "destructive" : "secondary"}>
      {STATUS_LABELS[status]}
    </Badge>
  );
}

export function VisibilityBadge({ visibility }: { visibility: Visibility }) {
  const variant =
    visibility === "published"
      ? "default"
      : visibility === "archived"
        ? "destructive"
        : "secondary";
  return <Badge variant={variant}>{VISIBILITY_LABELS[visibility]}</Badge>;
}

export function DevDataBadge({ dataset }: { dataset?: SyntheticDataset | null }) {
  if (dataset === "demo") {
    return (
      <Badge
        variant="outline"
        className="text-muted-foreground"
        title="Fictional place from the synthetic demonstration dataset"
      >
        Demo
      </Badge>
    );
  }
  return (
    <Badge variant="outline" title="Synthetic development data — not a real place">
      DEV data
    </Badge>
  );
}

/** Compact "★ 4.2 (18)" rating with an accessible label; nothing when there are no reviews. */
export function RatingChip({ rating }: { rating: RatingBrief | null | undefined }) {
  if (!rating) return <span className="text-muted-foreground">No reviews yet</span>;
  return (
    <span
      className="inline-flex items-center gap-1"
      aria-label={`Rated ${rating.overall_mean.toFixed(1)} out of 5 from ${rating.review_count} ${rating.review_count === 1 ? "review" : "reviews"}`}
    >
      <Star className="size-3.5 fill-rating text-rating" aria-hidden="true" />
      <span className="font-medium">{rating.overall_mean.toFixed(1)}</span>
      <span className="text-muted-foreground">({rating.review_count})</span>
    </span>
  );
}
