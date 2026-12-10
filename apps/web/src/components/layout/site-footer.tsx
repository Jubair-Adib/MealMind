"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BrandLockup } from "@/components/brand/logo";

export function SiteFooter() {
  const pathname = usePathname() ?? "/";
  if (pathname.startsWith("/admin")) return null;
  return (
    <footer className="mt-16 border-t border-white/10 bg-brand pb-24 text-white sm:pb-0">
      <div className="mx-auto grid w-full max-w-6xl gap-8 px-4 py-12 text-sm sm:grid-cols-[1.5fr_1fr_1fr]">
        <div className="space-y-3">
          <BrandLockup inverted />
          <p className="max-w-sm leading-relaxed text-white/75">
            Campus food discovery for University of Dhaka students — transparent taka prices,
            walking estimates, and verified student reviews across TSC, Curzon Hall, Nilkhet, and
            surrounding areas.
          </p>
        </div>
        <nav aria-label="Explore MealMind" className="space-y-2.5">
          <p className="font-semibold text-white">Explore &amp; tools</p>
          <div className="flex flex-col items-start gap-2 text-white/75">
            <Link href="/places" className="underline-offset-4 hover:text-white hover:underline">
              Explore food spots
            </Link>
            <Link
              href="/recommendations"
              className="underline-offset-4 hover:text-white hover:underline"
            >
              Personalised picks
            </Link>
            <Link href="/combo" className="underline-offset-4 hover:text-white hover:underline">
              Meal combo builder
            </Link>
            {/* Protected page: prefetching it while signed out caches the sign-in redirect,
                which would send students back to /login after they sign in. */}
            <Link
              href="/account/verification"
              prefetch={false}
              className="underline-offset-4 hover:text-white hover:underline"
            >
              Student email verification
            </Link>
          </div>
        </nav>
        <div className="space-y-2.5">
          <p className="font-semibold text-white">Transparency</p>
          <div className="flex flex-col items-start gap-2 text-white/75">
            <Link
              href="/about/data"
              className="underline-offset-4 hover:text-white hover:underline"
            >
              Data &amp; ratings
            </Link>
            <Link
              href="/about/survey"
              className="underline-offset-4 hover:text-white hover:underline"
            >
              DU student survey
            </Link>
            <Link
              href="/about/credits"
              className="underline-offset-4 hover:text-white hover:underline"
            >
              Photo and font credits
            </Link>
          </div>
          <p className="pt-2 text-xs leading-relaxed text-white/60">
            Hygiene scores reflect student impressions and checklist visits. Walking times are
            estimates.
          </p>
        </div>
      </div>
    </footer>
  );
}
