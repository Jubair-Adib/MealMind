import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { MyReviews } from "./my-reviews";

export const metadata: Metadata = { title: "My reviews" };

export default function MyReviewsPage() {
  return (
    <PageShell
      title="My reviews"
      description="Everything you have reviewed, including withdrawn reviews and moderator decisions."
      width="wide"
    >
      <RequireAuth>
        <MyReviews />
      </RequireAuth>
    </PageShell>
  );
}
