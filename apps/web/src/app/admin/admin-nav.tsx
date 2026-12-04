"use client";

import {
  BadgeCheck,
  FileSpreadsheet,
  FlaskConical,
  LayoutDashboard,
  ShieldAlert,
  Store,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/hooks/use-auth";
import { cn } from "@/lib/utils";

interface Item {
  href: string;
  label: string;
  icon: LucideIcon;
  adminOnly: boolean;
  exact?: boolean;
}

const ITEMS: Item[] = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard, adminOnly: false, exact: true },
  { href: "/admin/places", label: "Places and menus", icon: Store, adminOnly: true },
  { href: "/admin/imports", label: "Dataset imports", icon: FileSpreadsheet, adminOnly: true },
  { href: "/admin/moderation", label: "Review moderation", icon: ShieldAlert, adminOnly: false },
  { href: "/admin/verifications", label: "DU verification", icon: BadgeCheck, adminOnly: false },
  { href: "/admin/ml", label: "Learned ranking", icon: FlaskConical, adminOnly: true },
];

export function AdminNav() {
  const pathname = usePathname() ?? "";
  const { me } = useAuth();
  const role = me?.user.role;
  const items = ITEMS.filter((i) => !i.adminOnly || role === "admin");
  return (
    <nav
      aria-label="Manage sections"
      className="border-b bg-card lg:sticky lg:top-(--header-h) lg:h-[calc(100dvh-var(--header-h))] lg:w-60 lg:shrink-0 lg:border-r lg:border-b-0"
    >
      <ul className="rail flex scroll-px-4 gap-1 overflow-x-auto px-4 lg:flex-col lg:gap-0.5 lg:overflow-visible lg:px-3 lg:py-4">
        {items.map(({ href, label, icon: Icon, exact }) => {
          const active = exact ? pathname === href : pathname.startsWith(href);
          return (
            <li key={href} className="shrink-0">
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex h-12 items-center gap-2.5 rounded-md px-3 text-sm font-medium whitespace-nowrap transition-colors lg:h-10",
                  active
                    ? "bg-accent text-accent-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                <Icon className="size-4" aria-hidden="true" />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
