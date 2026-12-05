import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { AdminOverview } from "./admin-overview";
import { ManagerRedirect } from "./manager-redirect";

export const metadata: Metadata = { title: "Manage" };

export default function AdminHomePage() {
  return (
    <div className="w-full px-4 py-6 sm:px-6 sm:py-8">
      <h1 className="text-3xl font-bold">Manage MealMind</h1>
      <p className="mt-1 max-w-2xl text-muted-foreground">
        What needs attention for your institution. Every number comes from the live records; nothing
        here is estimated.
      </p>
      <ManagerRedirect />
      <div className="mt-6">
        <RequireAuth roles={["moderator", "admin"]}>
          <AdminOverview />
        </RequireAuth>
      </div>
    </div>
  );
}
