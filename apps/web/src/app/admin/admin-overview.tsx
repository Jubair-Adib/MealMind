"use client";

import {
  BadgeCheck,
  ChefHat,
  FileSpreadsheet,
  FlaskConical,
  Plus,
  ShieldAlert,
  Store,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { listAdminPlaces } from "@/services/admin-catalog";
import { getModelInfo } from "@/services/recommendations";
import { listModerationQueue } from "@/services/reviews";
import { listReviewQueue } from "@/services/verification";

interface Tile {
  key: string;
  value: number | string | null;
  label: string;
  href: string;
  action: string;
  icon: LucideIcon;
  adminOnly: boolean;
  urgent?: boolean;
}

/** Live counts from existing paged endpoints (each request asks only for totals). */
export function AdminOverview() {
  const { me } = useAuth();
  const isAdmin = me?.user.role === "admin";
  const [values, setValues] = useState<Record<string, number | string | null>>({});

  useEffect(() => {
    let cancelled = false;
    const set = (key: string, value: number | string | null) =>
      !cancelled && setValues((v) => ({ ...v, [key]: value }));
    listModerationQueue("open")
      .then((p) => set("reports", p.total))
      .catch(() => set("reports", null));
    listReviewQueue("pending")
      .then((p) => set("verifications", p.total))
      .catch(() => set("verifications", null));
    if (isAdmin) {
      listAdminPlaces("", "published")
        .then((p) => set("published", p.total))
        .catch(() => set("published", null));
      listAdminPlaces("", "draft")
        .then((p) => set("drafts", p.total))
        .catch(() => set("drafts", null));
      getModelInfo()
        .then((m) => set("model", m.available ? (m.model_version ?? "active") : "Weighted engine"))
        .catch(() => set("model", null));
    }
    return () => {
      cancelled = true;
    };
  }, [isAdmin]);

  const tiles: Tile[] = [
    {
      key: "reports",
      value: values.reports ?? null,
      label: "reviews waiting for moderation",
      href: "/admin/moderation",
      action: "Open the moderation queue",
      icon: ShieldAlert,
      adminOnly: false,
      urgent: true,
    },
    {
      key: "verifications",
      value: values.verifications ?? null,
      label: "DU verification requests pending",
      href: "/admin/verifications",
      action: "Review verification requests",
      icon: BadgeCheck,
      adminOnly: false,
      urgent: true,
    },
    {
      key: "published",
      value: values.published ?? null,
      label: "published places",
      href: "/admin/places",
      action: "Manage places and menus",
      icon: Store,
      adminOnly: true,
    },
    {
      key: "drafts",
      value: values.drafts ?? null,
      label: "draft places not yet public",
      href: "/admin/places",
      action: "Finish draft places",
      icon: FileSpreadsheet,
      adminOnly: true,
    },
    {
      key: "model",
      value: values.model ?? null,
      label: "ranks “Best overall” recommendations",
      href: "/admin/ml",
      action: "Open model management",
      icon: FlaskConical,
      adminOnly: true,
    },
  ];
  const visible = tiles.filter((t) => !t.adminOnly || isAdmin);
  return (
    <div className="space-y-8">
      {isAdmin ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-card p-3">
          <span className="mr-auto text-sm font-medium text-muted-foreground">
            Quick management actions
          </span>
          <Link href="/admin/places/new" className={buttonVariants({ size: "sm" })}>
            <Plus className="size-4" aria-hidden="true" />
            New place
          </Link>
          <Link
            href="/admin/canteen-demand"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <ChefHat className="size-4" aria-hidden="true" />
            Canteen dashboard
          </Link>
          <Link
            href="/admin/imports"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <FileSpreadsheet className="size-4" aria-hidden="true" />
            Dataset imports
          </Link>
        </div>
      ) : null}
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {visible.map((t) => {
          const Icon = t.icon;
          const isUrgent = t.urgent && typeof t.value === "number" && t.value > 0;
          return (
            <li
              key={t.key}
              className="flex flex-col justify-between rounded-lg border bg-card p-5 transition-colors hover:border-foreground/30"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <p
                    className={`font-display text-3xl font-bold tabular-nums ${isUrgent ? "text-destructive" : ""} ${typeof t.value === "string" ? "text-lg [overflow-wrap:anywhere]" : ""}`}
                  >
                    {t.key in values ? (t.value ?? "—") : "…"}
                  </p>
                  <span
                    className={`flex size-9 shrink-0 items-center justify-center rounded-md border ${isUrgent ? "border-destructive/30 bg-destructive/10 text-destructive" : "bg-muted/50 text-muted-foreground"}`}
                    aria-hidden="true"
                  >
                    <Icon className="size-4" />
                  </span>
                </div>
                <p className="mt-1 text-sm text-muted-foreground">{t.label}</p>
              </div>
              <Link
                href={t.href}
                className="mt-4 inline-block text-sm font-semibold text-teal underline underline-offset-4"
              >
                {t.action}
              </Link>
            </li>
          );
        })}
      </ul>
      <p className="text-sm text-muted-foreground">
        Imports, price changes and every moderation or model decision are recorded in the audit log
        with who did it and why.
      </p>
    </div>
  );
}
