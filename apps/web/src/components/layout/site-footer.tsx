"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogoMark } from "@/components/brand/logo";

export function SiteFooter() {
  const pathname = usePathname() ?? "/";
  if (pathname.startsWith("/admin")) return null;
  return (
    <footer className="mt-12 border-t bg-card pb-24 sm:pb-0">
      <div className="mx-auto grid w-full max-w-6xl gap-6 px-4 py-8 text-sm sm:grid-cols-[1.4fr_1fr_1fr]">
        <div className="flex gap-3">
          <LogoMark className="size-9" />
          <p className="max-w-sm text-muted-foreground">
            MealMind helps University of Dhaka students choose where to eat by budget, walk and what
            other students say. Built by Team 404 Not Found for the DU Internet Programming Lab.
          </p>
        </div>
        <nav aria-label="About MealMind" className="space-y-2">
          <p className="font-semibold">About the data</p>
          <p className="flex flex-col items-start gap-1.5 text-muted-foreground">
            <Link
              href="/about/data"
              className="underline-offset-4 hover:text-foreground hover:underline"
            >
              Data &amp; ratings
            </Link>
            <Link
              href="/about/credits"
              className="underline-offset-4 hover:text-foreground hover:underline"
            >
              Photo and font credits
            </Link>
          </p>
        </nav>
        <p className="text-muted-foreground">
          Hygiene scores are student impressions and our team&apos;s checklist, never an official
          inspection. Walking times are estimates.
        </p>
      </div>
    </footer>
  );
}
