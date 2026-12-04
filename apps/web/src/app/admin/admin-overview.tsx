"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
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
      adminOnly: false,
      urgent: true,
    },
    {
      key: "verifications",
      value: values.verifications ?? null,
      label: "DU verification requests pending",
      href: "/admin/verifications",
      action: "Review verification requests",
      adminOnly: false,
      urgent: true,
    },
    {
      key: "published",
      value: values.published ?? null,
      label: "published places",
      href: "/admin/places",
      action: "Manage places and menus",
      adminOnly: true,
    },
    {
      key: "drafts",
      value: values.drafts ?? null,
      label: "draft places not yet public",
      href: "/admin/places",
      action: "Finish draft places",
      adminOnly: true,
    },
    {
      key: "model",
      value: values.model ?? null,
      label: "ranks “Best overall” recommendations",
      href: "/admin/ml",
      action: "Open model management",
      adminOnly: true,
    },
  ];
  const visible = tiles.filter((t) => !t.adminOnly || isAdmin);
  return (
    <div className="space-y-8">
      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {visible.map((t) => (
          <li key={t.key} className="rounded-md border bg-card p-4">
            <p
              className={`font-display text-3xl font-bold tabular-nums ${t.urgent && typeof t.value === "number" && t.value > 0 ? "text-destructive" : ""} ${typeof t.value === "string" ? "text-lg [overflow-wrap:anywhere]" : ""}`}
            >
              {t.key in values ? (t.value ?? "—") : "…"}
            </p>
            <p className="text-sm text-muted-foreground">{t.label}</p>
            <Link
              href={t.href}
              className="mt-2 inline-block text-sm font-semibold text-teal underline underline-offset-4"
            >
              {t.action}
            </Link>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted-foreground">
        Imports, price changes and every moderation or model decision are recorded in the audit log
        with who did it and why.
        {isAdmin ? (
          <>
            {" "}
            <Link
              href="/admin/imports"
              className="font-semibold text-teal underline underline-offset-4"
            >
              Import collected data
            </Link>
          </>
        ) : null}
      </p>
    </div>
  );
}
