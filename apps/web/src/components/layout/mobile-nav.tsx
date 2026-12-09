"use client";

import {
  CalendarCheck,
  Compass,
  House,
  MessageSquareText,
  Sparkles,
  UserRound,
} from "lucide-react";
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
          href: "/plan",
          label: "Plan",
          icon: CalendarCheck,
          match: (p) => p.startsWith("/plan"),
        }
      : null,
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
  if (pathname.startsWith("/admin")) return null; // staff use the admin navigation
  return (
    <nav
      aria-label="Quick navigation"
      className="pb-safe fixed inset-x-0 bottom-0 z-[1100] border-t bg-card/95 backdrop-blur sm:hidden"
    >
      <div className="mx-auto flex max-w-md px-1">
        {items.map(({ href, label, icon: Icon, match }) => {
          const active = match(pathname);
          return (
            <Link
              key={label}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "group flex min-h-15 flex-1 flex-col items-center justify-center gap-1 text-xs transition-colors focus-visible:outline-none",
                active ? "font-semibold text-foreground" : "text-muted-foreground",
              )}
            >
              <span
                className={cn(
                  "flex h-7 w-12 items-center justify-center rounded-full transition-colors duration-200 group-focus-visible:ring-2 group-focus-visible:ring-ring",
                  active ? "bg-ticket text-ticket-foreground" : "group-hover:bg-muted",
                )}
              >
                <Icon className="size-5" aria-hidden="true" />
              </span>
              {label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
