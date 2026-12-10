"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogoMark, Wordmark } from "@/components/brand/logo";
import { UserNav } from "@/components/layout/user-nav";
import { publicConfig } from "@/lib/config";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/places", label: "Explore", match: (p: string) => p.startsWith("/places") },
  {
    href: "/recommendations",
    label: "For you",
    match: (p: string) => p.startsWith("/recommendations"),
  },
  { href: "/combo", label: "Build a meal", match: (p: string) => p.startsWith("/combo") },
  { href: "/plan", label: "Plan a meal", match: (p: string) => p.startsWith("/plan") },
];

/** Modern frosted top bar: brand mark + two-tone wordmark, pill nav tabs, search, account. */
export function SiteHeader() {
  const pathname = usePathname() ?? "/";
  if (pathname.startsWith("/admin")) return <AdminHeader />;
  return (
    <header className="pt-safe sticky top-0 z-[1000] border-b bg-card/90 shadow-2xs backdrop-blur-md supports-[backdrop-filter]:bg-card/80">
      <div className="mx-auto flex h-(--header-h) w-full max-w-6xl items-center gap-3 px-4 sm:gap-5">
        <Link
          href="/"
          className="flex items-center gap-2.5 rounded-lg focus-visible:outline-offset-4"
          aria-label={`${publicConfig.appName} home`}
        >
          <LogoMark />
          <Wordmark className="text-[1.35rem] max-[399px]:hidden" />
        </Link>
        <nav aria-label="Main" className="flex items-center gap-1">
          {LINKS.map((l) => {
            const active = l.match(pathname);
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "rounded-full px-3.5 py-1.5 text-sm font-semibold transition-colors",
                  l.href !== "/places" && "max-sm:hidden",
                  l.href === "/combo" && "max-lg:hidden",
                  active
                    ? "bg-brand text-white shadow-2xs"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <form
          action="/places"
          role="search"
          aria-label="Search MealMind"
          className={cn(
            "ml-auto hidden max-w-xs flex-1",
            pathname === "/places" ? "lg:hidden" : "lg:block",
          )}
        >
          <label htmlFor="header-q" className="sr-only">
            Quick search for a place or dish
          </label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              id="header-q"
              name="q"
              type="search"
              maxLength={100}
              placeholder="Search tehari, malai cha, TSC…"
              className="h-9.5 w-full rounded-full border border-border bg-canvas pr-3.5 pl-9.5 text-sm outline-none placeholder:text-muted-foreground hover:border-foreground/30 focus-visible:border-ring focus-visible:bg-card focus-visible:ring-3 focus-visible:ring-ring/30"
            />
          </div>
        </form>
        <div className="ml-auto lg:ml-0">
          <UserNav />
        </div>
      </div>
    </header>
  );
}

function AdminHeader() {
  return (
    <header className="pt-safe sticky top-0 z-[1000] border-b border-white/15 bg-brand text-white shadow-xs">
      <div className="mx-auto flex h-(--header-h) w-full max-w-7xl min-w-0 items-center gap-2 px-4 sm:gap-3">
        <Link
          href="/admin"
          className="flex min-w-0 items-center gap-2.5 rounded-lg"
          aria-label="Manage MealMind"
        >
          <LogoMark className="size-8 shrink-0 ring-1 ring-white/20" />
          <Wordmark inverted className="text-lg max-[419px]:hidden" />
          <span className="rounded-full bg-ticket px-2 py-0.5 text-[0.7rem] font-semibold text-ticket-foreground">
            Admin
          </span>
        </Link>
        <Link
          href="/"
          className="ml-auto shrink-0 rounded-full border border-white/20 px-3 py-1.5 text-xs font-medium text-white/90 transition-colors hover:bg-white/10 hover:text-white"
        >
          <span className="sm:hidden">Student app</span>
          <span className="max-sm:hidden">Back to student app</span>
        </Link>
        <UserNav tone="dark" />
      </div>
    </header>
  );
}

/** Static, same-height placeholder while the route-aware header resolves (no layout shift). */
export function HeaderFallback() {
  return <div className="h-(--header-h) border-b bg-card" aria-hidden="true" />;
}
