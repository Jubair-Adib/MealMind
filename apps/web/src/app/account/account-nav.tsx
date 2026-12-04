"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const ITEMS = [
  { href: "/account", label: "Profile and security", exact: true },
  { href: "/account/preferences", label: "Preferences" },
  { href: "/account/saved", label: "Saved places" },
  { href: "/account/reviews", label: "My reviews" },
  { href: "/account/verification", label: "DU verification" },
];

export function AccountNav() {
  const pathname = usePathname() ?? "";
  return (
    <nav aria-label="Account sections" className="border-b bg-card">
      <ul className="rail mx-auto flex w-full max-w-3xl scroll-px-4 gap-1 overflow-x-auto px-4">
        {ITEMS.map((item) => {
          const active = item.exact ? pathname === item.href : pathname.startsWith(item.href);
          return (
            <li key={item.href} className="shrink-0">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex h-12 items-center px-3 text-sm font-medium whitespace-nowrap transition-colors",
                  active ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                  "after:absolute after:inset-x-3 after:bottom-0 after:h-[3px] after:rounded-t-sm after:bg-teal",
                  active ? "after:opacity-100" : "after:opacity-0",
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
