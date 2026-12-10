"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { StarDisplay } from "@/components/reviews/stars";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDate } from "@/lib/catalog-format";
import { REVIEW_STATUS_LABELS } from "@/lib/reviews-format";
import { ApiError } from "@/services/api-client";
import { listMyReviews } from "@/services/reviews";
import type { AccountReview, Page } from "@/types/api";

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; page: Page<AccountReview>; items: AccountReview[] };

export function MyReviews() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    listMyReviews()
      .then((page) => !cancelled && setState({ kind: "ready", page, items: page.items }))
      .catch(
        (e: unknown) =>
          !cancelled &&
          setState({
            kind: "error",
            message: e instanceof ApiError ? e.message : "Could not load your reviews.",
          }),
      );
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  if (state.kind === "loading") {
    return (
      <div className="space-y-3" aria-busy="true">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-20 w-full" />
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <ErrorState
        message={state.message}
        onRetry={() => {
          setState({ kind: "loading" });
          setAttempt((a) => a + 1);
        }}
      />
    );
  }
  if (state.items.length === 0) {
    return (
      <EmptyState
        title="No reviews yet"
        action={
          <Link href="/places" className={buttonVariants({ className: "h-10" })}>
            Find a place to review
          </Link>
        }
      >
        Rate a place you ate at — it takes about 30 seconds and helps other students.
      </EmptyState>
    );
  }
  return (
    <div className="space-y-3">
      <ul className="divide-y rounded-(--radius-surface) border bg-card">
        {state.items.map((r) => (
          <li key={r.id} className="space-y-1.5 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href={`/places/${r.place.slug}#reviews`}
                className="font-medium underline-offset-4 hover:underline"
              >
                {r.place.name}
              </Link>
              <Badge variant={r.status === "published" ? "secondary" : "outline"}>
                {REVIEW_STATUS_LABELS[r.status]}
              </Badge>
            </div>
            <p className="flex items-center gap-2 text-sm">
              <StarDisplay value={r.rating_overall} />
              <span>{r.rating_overall}/5</span>
              <span className="text-muted-foreground">· updated {formatDate(r.updated_at)}</span>
            </p>
            {r.comment ? <p className="text-sm text-muted-foreground">{r.comment}</p> : null}
            {r.moderation_note ? (
              <p className="rounded-md bg-muted p-2 text-sm">
                <span className="font-medium">Moderator note:</span> {r.moderation_note}
              </p>
            ) : null}
          </li>
        ))}
      </ul>
      {state.items.length < state.page.total ? (
        <Button
          type="button"
          variant="outline"
          className="h-10"
          onClick={async () => {
            const next = await listMyReviews(state.items.length);
            setState({ kind: "ready", page: next, items: [...state.items, ...next.items] });
          }}
        >
          Show more
        </Button>
      ) : null}
    </div>
  );
}
