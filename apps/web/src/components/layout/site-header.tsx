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

/** Slim top bar: brand, the student destinations, a search field (desktop), account. */
export function SiteHeader() {
  const pathname = usePathname() ?? "/";
  if (pathname.startsWith("/admin")) return <AdminHeader />;
  return (
    <header className="pt-safe sticky top-0 z-[1000] border-b bg-card/95 backdrop-blur supports-[backdrop-filter]:bg-card/85">
      <div className="mx-auto flex h-(--header-h) w-full max-w-6xl items-center gap-3 px-4 sm:gap-6">
        <Link
          href="/"
          className="flex items-center gap-2 rounded-md focus-visible:outline-offset-4"
          aria-label={`${publicConfig.appName} home`}
        >
          <LogoMark />
          <Wordmark className="max-[399px]:hidden" />
        </Link>
        <nav aria-label="Main" className="flex h-full items-stretch">
          {LINKS.map((l) => {
            const active = l.match(pathname);
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex items-center px-2.5 text-[0.95rem] font-medium transition-colors sm:px-3",
                  l.href !== "/places" && "max-sm:hidden",
                  l.href === "/combo" && "max-lg:hidden",
                  active ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                  "after:absolute after:inset-x-2.5 after:bottom-0 after:h-[3px] after:rounded-t-sm after:bg-teal after:transition-transform after:duration-200 sm:after:inset-x-3",
                  active ? "after:scale-x-100" : "after:scale-x-0",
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
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              id="header-q"
              name="q"
              type="search"
              maxLength={100}
              placeholder="Search tehari, cha, a place…"
              className="h-9 w-full rounded-md border border-input bg-canvas pr-3 pl-9 text-sm outline-none placeholder:text-muted-foreground hover:border-foreground/40 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/40"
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
    <header className="pt-safe sticky top-0 z-[1000] border-b border-white/10 bg-ink text-white">
      <div className="mx-auto flex h-(--header-h) w-full max-w-7xl items-center gap-3 px-4">
        <Link
          href="/admin"
          className="flex items-center gap-2 rounded-md"
          aria-label="Manage MealMind"
        >
          <LogoMark className="size-7" />
          <span className="font-display text-lg font-bold">Manage</span>
        </Link>
        <Link
          href="/"
          className="ml-auto rounded-md px-2 py-1 text-sm text-white/80 underline-offset-4 hover:text-white hover:underline"
        >
          <span className="sm:hidden">Student app</span>
          <span className="max-sm:hidden">Back to the student app</span>
        </Link>
        <UserNav tone="dark" />
      </div>
    </header>
  );
}

/** Static, same-height placeholder while the route-aware header resolves (no layout shift). */
export function HeaderFallback() {
  return (
    <div className="pt-safe border-b bg-card" aria-hidden="true">
      <div className="mx-auto flex h-(--header-h) w-full max-w-6xl items-center gap-2 px-4">
        <LogoMark />
        <Wordmark className="max-[399px]:hidden" />
      </div>
    </div>
  );
}
