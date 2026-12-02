"use client";

import { Compass, House, MessageSquareText, Sparkles, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ComponentType } from "react";
import { useAuth } from "@/hooks/use-auth";
import { cn } from "@/lib/utils";

interface Item {
  href: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  match: (path: string) => boolean;
}

/** Thumb-reachable bottom navigation on phones (hidden from `sm` up). */
export function MobileNav() {
  const pathname = usePathname();
  const { me } = useAuth();
  const candidates: (Item | null)[] = [
    { href: "/", label: "Home", icon: House, match: (p) => p === "/" },
    {
      href: "/places",
      label: "Explore",
      icon: Compass,
      match: (p) => p.startsWith("/places"),
    },
    {
      href: "/recommendations",
      label: "For you",
      icon: Sparkles,
      match: (p) => p.startsWith("/recommendations"),
    },
    me
      ? {
          href: "/account/reviews",
          label: "Reviews",
          icon: MessageSquareText,
          match: (p) => p.startsWith("/account/reviews"),
        }
      : null,
    {
      href: me ? "/account" : "/login",
      label: me ? "Account" : "Sign in",
      icon: UserRound,
      match: (p) => p === "/account" || p.startsWith("/login"),
    },
  ];
  const items = candidates.filter((i): i is Item => i !== null);
  return (
    <nav
      aria-label="Quick navigation"
      className="fixed inset-x-0 bottom-0 z-[1100] border-t bg-background/95 pb-[env(safe-area-inset-bottom)] backdrop-blur sm:hidden"
    >
      <div className="mx-auto flex max-w-md">
        {items.map(({ href, label, icon: Icon, match }) => {
          const active = match(pathname);
          return (
            <Link
              key={label}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] transition-colors focus-visible:bg-muted focus-visible:outline-none",
                active ? "font-medium text-primary" : "text-muted-foreground",
              )}
            >
              <Icon className="size-5" />
              {label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
