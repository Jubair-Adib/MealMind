import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageShell } from "@/components/layout/page-shell";
import { AccountView } from "./account-view";

export const metadata: Metadata = { title: "Account settings" };

export default function AccountPage() {
  return (
    <PageShell title="Account settings" width="wide">
      <RequireAuth>
        <AccountView />
      </RequireAuth>
    </PageShell>
  );
}
