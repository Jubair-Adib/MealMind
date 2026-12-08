"use client";

import {
  BadgeCheck,
  ChefHat,
  ClipboardList,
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
import type { UserRole } from "@/types/api";
import { cn } from "@/lib/utils";

interface Item {
  href: string;
  label: string;
  icon: LucideIcon;
  /** Roles that see this section (the API enforces access on every request). */
  roles: UserRole[];
  exact?: boolean;
}

const ADMIN: UserRole[] = ["admin"];
const STAFF: UserRole[] = ["admin", "moderator"];

const ITEMS: Item[] = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard, roles: STAFF, exact: true },
  { href: "/admin/places", label: "Places and menus", icon: Store, roles: ADMIN },
  { href: "/admin/imports", label: "Dataset imports", icon: FileSpreadsheet, roles: ADMIN },
  {
    href: "/admin/canteen-demand",
    label: "Canteen dashboard",
    icon: ChefHat,
    roles: ["admin", "canteen_manager"],
  },
  { href: "/admin/moderation", label: "Review moderation", icon: ShieldAlert, roles: STAFF },
  { href: "/admin/verifications", label: "DU verification", icon: BadgeCheck, roles: STAFF },
  { href: "/admin/ml", label: "Learned ranking", icon: FlaskConical, roles: ADMIN },
  { href: "/admin/survey", label: "Survey field list", icon: ClipboardList, roles: ADMIN },
];

export function AdminNav() {
  const pathname = usePathname() ?? "";
  const { me } = useAuth();
  const role = me?.user.role;
  const items = ITEMS.filter((i) => role !== undefined && i.roles.includes(role));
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
