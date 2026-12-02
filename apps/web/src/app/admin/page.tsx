import type { Metadata } from "next";
import Link from "next/link";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";

export const metadata: Metadata = { title: "Manage" };

const LINKS = [
  {
    href: "/admin/places",
    title: "Food places & menus",
    text: "Create, edit, publish and archive places; manage menus, prices and field observations.",
    admin: true,
  },
  {
    href: "/admin/imports",
    title: "Dataset imports",
    text: "Preview and import collected CSV data with row-level validation.",
    admin: true,
  },
  {
    href: "/admin/moderation",
    title: "Review moderation",
    text: "Handle reported and held student reviews; hide or restore with a recorded reason.",
    admin: false,
  },
  {
    href: "/admin/verifications",
    title: "DU-student verification",
    text: "Review pending verification requests.",
    admin: false,
  },
];

export default function AdminHomePage() {
  return (
    <PageShell title="Manage MealMind" width="wide">
      <RequireAuth roles={["moderator", "admin"]}>
        <ul className="divide-y rounded-lg border">
          {LINKS.map((l) => (
            <li key={l.href}>
              <Link
                href={l.href}
                className="block p-4 hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none"
              >
                <span className="font-medium">{l.title}</span>
                {l.admin ? (
                  <span className="ml-2 text-xs text-muted-foreground">(admins)</span>
                ) : null}
                <span className="mt-0.5 block text-sm text-muted-foreground">{l.text}</span>
              </Link>
            </li>
          ))}
        </ul>
      </RequireAuth>
    </PageShell>
  );
}
