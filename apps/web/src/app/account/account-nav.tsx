"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const ITEMS = [
  { href: "/account", label: "Profile and security", exact: true },
  { href: "/account/preferences", label: "Preferences" },
  { href: "/account/saved", label: "Saved places" },
  { href: "/account/reviews", label: "My reviews" },
  { href: "/account/verification", label: "Student email" },
];

export function AccountNav() {
  const pathname = usePathname() ?? "";
  return (
    <nav
      aria-label="Account sections"
      className="border-b bg-card lg:sticky lg:top-(--header-h) lg:self-start lg:border-0 lg:bg-transparent lg:pt-12"
    >
      <ul className="rail flex w-full scroll-px-4 gap-1 overflow-x-auto [mask-image:linear-gradient(to_right,black_85%,transparent)] px-4 lg:flex-col lg:gap-0.5 lg:overflow-visible lg:[mask-image:none] lg:px-0">
        {ITEMS.map((item) => {
          const active = item.exact ? pathname === item.href : pathname.startsWith(item.href);
          return (
            <li key={item.href} className="shrink-0">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex h-12 items-center px-3 text-sm font-medium whitespace-nowrap transition-colors lg:h-10 lg:rounded-(--radius-control)",
                  active ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                  "after:absolute after:inset-x-3 after:bottom-0 after:h-[3px] after:rounded-t-sm after:bg-teal lg:after:hidden",
                  active
                    ? "after:opacity-100 lg:bg-secondary"
                    : "after:opacity-0 lg:hover:bg-muted",
                )}
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
