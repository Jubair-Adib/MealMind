"use client";

import { MessageSquarePlus, PencilLine } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { RatingSummary } from "@/components/reviews/rating-summary";
import { ReviewForm } from "@/components/reviews/review-form";
import { ReviewItem } from "@/components/reviews/review-item";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { REVIEW_STATUS_LABELS } from "@/lib/reviews-format";
import { ApiError } from "@/services/api-client";
import { getMyReview, listReviews } from "@/services/reviews";
import type { Review, ReviewListResponse, ReviewSort } from "@/types/api";

const PAGE = 10;
const SORTS: { value: ReviewSort; label: string }[] = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "highest", label: "Highest rated" },
  { value: "lowest", label: "Lowest rated" },
];

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: ReviewListResponse; items: Review[] };

export function ReviewsSection({ slug, placeName }: { slug: string; placeName: string }) {
  const { status, me } = useAuth();
  const [sort, setSort] = useState<ReviewSort>("newest");
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [mine, setMine] = useState<Review | null>(null);
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const signedIn = status === "authenticated" && me !== null;
  const emailConfirmed = Boolean(me?.user.email_verified_at);

  useEffect(() => {
    const controller = new AbortController();
    listReviews(slug, { sort, limit: PAGE }, controller.signal)
      .then((data) => setState({ kind: "ready", data, items: data.items }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          kind: "error",
          message: error instanceof ApiError ? error.message : "Could not load reviews.",
        });
      });
    return () => controller.abort();
  }, [slug, sort, attempt]);

  useEffect(() => {
    if (!signedIn) return;
    let cancelled = false;
    getMyReview(slug)
      .then((review) => !cancelled && setMine(review))
      .catch(() => !cancelled && setMine(null));
    return () => {
      cancelled = true;
    };
  }, [slug, signedIn]);

  const reload = useCallback(() => {
    setState({ kind: "loading" });
    setAttempt((a) => a + 1);
  }, []);

  async function loadMore() {
    if (state.kind !== "ready") return;
    setLoadingMore(true);
    try {
      const next = await listReviews(slug, { sort, limit: PAGE, offset: state.items.length });
      setState({ kind: "ready", data: next, items: [...state.items, ...next.items] });
    } finally {
      setLoadingMore(false);
    }
  }

  const ownActive = mine !== null && mine.status !== "withdrawn";
  return (
    <section aria-labelledby="reviews-heading" className="space-y-5" id="reviews">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="reviews-heading" className="text-lg font-semibold">
          Student reviews
        </h2>
        {signedIn &&
        emailConfirmed &&
        !editing &&
        (!mine || mine.status === "published" || mine.status === "withdrawn") ? (
          <Button type="button" className="h-10" onClick={() => setEditing(true)}>
            {ownActive ? (
              <>
                <PencilLine className="size-4" aria-hidden="true" /> Edit your review
              </>
            ) : (
              <>
                <MessageSquarePlus className="size-4" aria-hidden="true" /> Write a review
              </>
            )}
          </Button>
        ) : null}
      </div>

      {notice ? (
        <p role="status" className="rounded-md bg-accent p-3 text-sm text-accent-foreground">
          {notice}
        </p>
      ) : null}

      {!signedIn && status !== "loading" ? (
        <p className="text-sm text-muted-foreground">
          <Link
            href={`/login?next=${encodeURIComponent(`/places/${slug}`)}`}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            Sign in
          </Link>{" "}
          to rate {placeName}. It takes about 30 seconds.
        </p>
      ) : null}
      {signedIn && !emailConfirmed ? (
        <p className="text-sm text-muted-foreground">
          Confirm your email address to write reviews (see{" "}
          <Link href="/account" className="text-primary underline-offset-4 hover:underline">
            your account
          </Link>
          ).
        </p>
      ) : null}
      {mine && (mine.status === "hidden" || mine.status === "pending") ? (
        <p className="text-sm text-muted-foreground">
          Your review is {REVIEW_STATUS_LABELS[mine.status].toLowerCase()}.{" "}
          <Link href="/account/reviews" className="text-primary underline-offset-4 hover:underline">
            See your reviews
          </Link>
        </p>
      ) : null}

      {editing ? (
        <div className="animate-enter rounded-xl border bg-card p-4 sm:p-5">
          <h3 className="mb-4 font-medium">
            {ownActive ? "Edit your review" : `Rate ${placeName}`}
          </h3>
          <ReviewForm
            slug={slug}
            existing={mine}
            onCancel={() => setEditing(false)}
            onSaved={(review, message) => {
              setMine(review);
              setEditing(false);
              setNotice(message);
              reload();
            }}
          />
        </div>
      ) : null}

      {state.kind === "loading" ? (
        <div className="space-y-3" aria-busy="true" aria-label="Loading reviews">
          <Skeleton className="h-10 w-32" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : state.kind === "error" ? (
        <ErrorState message={state.message} onRetry={reload} />
      ) : (
        <div className="animate-enter space-y-5">
          <RatingSummary summary={state.data.summary} />
          {state.data.total === 0 ? (
            <EmptyState title="No reviews yet">
              Be the first student to share how the food, hygiene and prices were.
            </EmptyState>
          ) : (
            <div>
              <div className="flex items-center justify-between gap-2 border-b pb-2">
                <p className="text-sm text-muted-foreground" role="status">
                  Showing {state.items.length} of {state.data.total}
                </p>
                <div className="flex items-center gap-2">
                  <Label htmlFor="review-sort" className="text-sm text-muted-foreground">
                    Sort
                  </Label>
                  <select
                    id="review-sort"
                    value={sort}
                    onChange={(e) => {
                      setState({ kind: "loading" });
                      setSort(e.target.value as ReviewSort);
                    }}
                    className="h-9 rounded-lg border border-input bg-background px-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    {SORTS.map((s) => (
                      <option key={s.value} value={s.value}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="divide-y">
                {state.items.map((review) => (
                  <ReviewItem
                    key={review.id}
                    review={review}
                    canReport={signedIn && emailConfirmed}
                  />
                ))}
              </div>
              {state.items.length < state.data.total ? (
                <Button
                  type="button"
                  variant="outline"
                  className="mt-2 h-10 w-full sm:w-auto"
                  onClick={loadMore}
                  disabled={loadingMore}
                >
                  {loadingMore ? "Loading…" : "Show more reviews"}
                </Button>
              ) : null}
            </div>
          )}
          <p className="text-xs text-muted-foreground">
            Reviews must be about your own visit. Moderators hide spam, abuse and personal
            information.{" "}
            <Link href="/about/data" className="underline underline-offset-4">
              How ratings and data work
            </Link>
          </p>
        </div>
      )}
    </section>
  );
}
