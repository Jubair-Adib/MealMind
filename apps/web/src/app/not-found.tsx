import { SearchX } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = { title: "Page not found" };

/** 404: say what happened and offer the two places most people want next. */
export default function NotFound() {
  return (
    <div className="mx-auto flex w-full max-w-xl flex-1 flex-col items-start justify-center gap-5 px-4 py-20">
      <span className="flex size-12 items-center justify-center rounded-full bg-secondary text-teal">
        <SearchX className="size-6" aria-hidden="true" />
      </span>
      <h1 className="text-page-title">This page does not exist</h1>
      <p className="text-[1.0625rem] leading-relaxed text-muted-foreground">
        The link may be old or mistyped. Food places, menus and prices are all reachable from
        Explore.
      </p>
      <div className="flex flex-wrap gap-2.5">
        <Link href="/places" className={buttonVariants({ size: "lg" })}>
          Explore places
        </Link>
        <Link href="/" className={buttonVariants({ variant: "outline", size: "lg" })}>
          Go to the home page
        </Link>
      </div>
    </div>
  );
}
