"use client";

import { useState, type FormEvent } from "react";
import { StarInput } from "@/components/reviews/stars";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { todayInDhaka } from "@/lib/reviews-format";
import { ApiError } from "@/services/api-client";
import { saveReview, withdrawReview } from "@/services/reviews";
import type { Review, ReviewInput } from "@/types/api";

const MAX_COMMENT = 1000;

function initial(review: Review | null): ReviewInput {
  return {
    rating_overall: review?.rating_overall ?? 0,
    rating_food_quality: review?.rating_food_quality ?? 0,
    rating_taste: review?.rating_taste ?? null,
    rating_hygiene: review?.rating_hygiene ?? null,
    rating_environment: review?.rating_environment ?? null,
    rating_value: review?.rating_value ?? null,
    comment: review?.comment ?? "",
    visited_on: review?.visited_on ?? todayInDhaka(),
  };
}

/**
 * Quick structured review: two required star ratings, four optional ones, an optional comment
 * and the visit date -- designed to take about 30 seconds.
 */
export function ReviewForm({
  slug,
  existing,
  onSaved,
  onCancel,
}: {
  slug: string;
  existing: Review | null;
  onSaved: (review: Review, message: string) => void;
  onCancel?: () => void;
}) {
  const [form, setForm] = useState<ReviewInput>(() => initial(existing));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const editing = existing !== null && existing.status !== "withdrawn";
  const today = todayInDhaka();

  const set = <K extends keyof ReviewInput>(key: K, value: ReviewInput[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (!form.rating_overall) next.rating_overall = "Choose an overall rating.";
    if (!form.rating_food_quality) next.rating_food_quality = "Rate the food quality.";
    if (form.visited_on && form.visited_on > today)
      next.visited_on = "The visit date cannot be in the future.";
    setErrors(next);
    setFormError(null);
    if (Object.keys(next).length) return;
    setPending(true);
    try {
      const saved = await saveReview(slug, {
        ...form,
        comment: form.comment?.trim() ? form.comment.trim() : null,
        visited_on: form.visited_on || null,
      });
      onSaved(saved, editing ? "Your review was updated." : "Thanks! Your review is published.");
    } catch (error) {
      if (error instanceof ApiError) {
        const fields = error.fieldErrors();
        setErrors(
          Object.fromEntries(Object.entries(fields).filter(([, v]) => v)) as Record<string, string>,
        );
        setFormError(error.message);
      } else setFormError("Could not save your review. Please try again.");
    } finally {
      setPending(false);
    }
  }

  async function withdraw() {
    setPending(true);
    setFormError(null);
    try {
      const saved = await withdrawReview(slug);
      onSaved(saved, "Your review was withdrawn. You can publish it again any time.");
    } catch (error) {
      setFormError(error instanceof ApiError ? error.message : "Could not withdraw your review.");
    } finally {
      setPending(false);
    }
  }

  const comment = form.comment ?? "";
  return (
    <form noValidate onSubmit={submit} className="space-y-5" aria-label="Your review">
      {formError ? (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {formError}
        </p>
      ) : null}
      <p className="text-sm text-muted-foreground">
        Takes about 30 seconds: two ratings are required, everything else is optional.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <StarInput
          label="Overall"
          required
          value={form.rating_overall || null}
          onChange={(v) => set("rating_overall", v ?? 0)}
          error={errors.rating_overall}
        />
        <StarInput
          label="Food quality"
          required
          value={form.rating_food_quality || null}
          onChange={(v) => set("rating_food_quality", v ?? 0)}
          error={errors.rating_food_quality}
        />
      </div>
      <fieldset className="space-y-3 rounded-lg border p-3">
        <legend className="px-1 text-sm font-medium">More ratings (optional)</legend>
        <div className="grid gap-4 sm:grid-cols-2">
          <StarInput
            label="Taste"
            value={form.rating_taste}
            onChange={(v) => set("rating_taste", v)}
          />
          <StarInput
            label="Hygiene"
            value={form.rating_hygiene}
            onChange={(v) => set("rating_hygiene", v)}
            hint="Your impression of cleanliness — not an inspection."
          />
          <StarInput
            label="Environment"
            value={form.rating_environment}
            onChange={(v) => set("rating_environment", v)}
            hint="Seating, space, noise, shade."
          />
          <StarInput
            label="Value for money"
            value={form.rating_value}
            onChange={(v) => set("rating_value", v)}
          />
        </div>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
        <div className="space-y-1.5">
          <Label htmlFor="review-comment">Comment (optional)</Label>
          <Textarea
            id="review-comment"
            rows={3}
            maxLength={MAX_COMMENT}
            value={comment}
            onChange={(e) => set("comment", e.target.value)}
            placeholder="What did you eat? Anything others should know?"
            aria-invalid={errors.comment ? true : undefined}
            aria-describedby="review-comment-hint"
          />
          <p
            id="review-comment-hint"
            className={`text-xs ${errors.comment ? "text-destructive" : "text-muted-foreground"}`}
          >
            {errors.comment ??
              `No links or personal details. ${MAX_COMMENT - comment.length} characters left.`}
          </p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="review-visited">Visit date</Label>
          <input
            id="review-visited"
            type="date"
            max={today}
            value={form.visited_on ?? ""}
            onChange={(e) => set("visited_on", e.target.value || null)}
            aria-invalid={errors.visited_on ? true : undefined}
            className="h-10 w-full rounded-lg border border-input bg-background px-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
          />
          {errors.visited_on ? (
            <p className="text-xs text-destructive">{errors.visited_on}</p>
          ) : null}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" className="h-11 px-5" disabled={pending}>
          {pending ? "Saving…" : editing ? "Update review" : "Publish review"}
        </Button>
        {onCancel ? (
          <Button
            type="button"
            variant="ghost"
            className="h-11"
            onClick={onCancel}
            disabled={pending}
          >
            Cancel
          </Button>
        ) : null}
        {editing ? (
          <Button
            type="button"
            variant="outline"
            className="ml-auto h-11"
            onClick={withdraw}
            disabled={pending}
          >
            Withdraw review
          </Button>
        ) : null}
      </div>
    </form>
  );
}
