import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { AdminOverview } from "./admin-overview";
import { ManagerRedirect } from "./manager-redirect";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = { title: "Manage" };

export default function AdminHomePage() {
  return (
    <div className="w-full max-w-6xl px-4 pt-8 pb-16 sm:px-8">
      <PageHeader
        title={"Manage MealMind"}
        description={
          <>
            What needs attention for your institution. Every number comes from the live records;
            nothing here is estimated.
          </>
        }
      />
      <ManagerRedirect />
      <div className="mt-8">
        <RequireAuth roles={["moderator", "admin"]}>
          <AdminOverview />
        </RequireAuth>
      </div>
    </div>
  );
}
